using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using RabbitMQ.Client;

namespace VolgaAsk;

public sealed class OutboxPublisher(IServiceScopeFactory scopes, ConnectionFactory broker, KbFiles files,
    ILogger<OutboxPublisher> logger) : BackgroundService
{
    private const string QueueName = "document_processing";
    private const int BatchSize = 32;
    private const int DeliveryTimeoutMilliseconds = 2 * 60 * 60 * 1000;
    private static readonly TimeSpan PollInterval = TimeSpan.FromSeconds(3);
    private static readonly TimeSpan BrokerTimeout = TimeSpan.FromSeconds(15);
    private static readonly TimeSpan CleanupInterval = TimeSpan.FromHours(1);
    private static readonly TimeSpan PublishedRetention = TimeSpan.FromDays(7);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var nextCleanup = DateTime.UtcNow;
        using var timer = new PeriodicTimer(PollInterval);
        do
        {
            try { await Task.WhenAll(PublishIndexingBatch(stoppingToken), PublishReviewBatch(stoppingToken)); }
            catch (Exception error) when (!stoppingToken.IsCancellationRequested)
            {
                logger.LogWarning(error, "Публикация команд обработки отложена до следующего опроса");
            }

            if (DateTime.UtcNow < nextCleanup) continue;
            try
            {
                await Cleanup(stoppingToken);
                nextCleanup = DateTime.UtcNow + CleanupInterval;
            }
            catch (Exception error) when (!stoppingToken.IsCancellationRequested)
            {
                logger.LogWarning(error, "Не удалось очистить опубликованные команды и временные файлы");
            }
        } while (await timer.WaitForNextTickAsync(stoppingToken));
    }

    private async Task PublishIndexingBatch(CancellationToken ct)
    {
        await using var scope = scopes.CreateAsyncScope();
        var store = scope.ServiceProvider.GetRequiredService<KbStore>();
        if (!await store.Outbox.AnyAsync(message => message.PublishedAt == null, ct)) return;

        using var connect = CancellationTokenSource.CreateLinkedTokenSource(ct);
        connect.CancelAfter(BrokerTimeout);
        await using var connection = await broker.CreateConnectionAsync(connect.Token);
        await using var channel = await connection.CreateChannelAsync(new CreateChannelOptions(
            publisherConfirmationsEnabled: true, publisherConfirmationTrackingEnabled: true), connect.Token);
        await channel.QueueDeclareAsync(QueueName, durable: true, exclusive: false, autoDelete: false,
            arguments: new Dictionary<string, object?>
            {
                ["x-single-active-consumer"] = true,
                ["x-consumer-timeout"] = DeliveryTimeoutMilliseconds,
            }, cancellationToken: connect.Token);

        for (var index = 0; index < BatchSize; index++)
            if (!await PublishNextIndexingCommand(store, channel, ct)) break;
    }

    private static async Task<bool> PublishNextIndexingCommand(KbStore store, IChannel channel, CancellationToken ct)
    {
        await using var transaction = await store.Database.BeginTransactionAsync(ct);
        var pendingIds = await store.Database.SqlQuery<Guid>($"""
            SELECT message_id AS "Value" FROM kb_outbox WHERE published_at IS NULL
            ORDER BY created_at, message_id LIMIT 1 FOR UPDATE SKIP LOCKED
            """).ToListAsync(ct);
        if (pendingIds.Count == 0) return false;
        var message = await store.Outbox.SingleAsync(row => row.MessageId == pendingIds[0], ct);
        var body = JsonSerializer.SerializeToUtf8Bytes(new
        {
            message_id = message.MessageId,
            message_type = message.MessageType,
            document_id = message.DocumentId,
            file_path = message.MessageType == OutboxMessage.IndexDocument ? KbFiles.RelativePath(message.DocumentId) : null,
        });
        await PublishConfirmed(channel, QueueName, message.MessageId, body, ct);
        message.PublishedAt = DateTime.UtcNow;
        await store.SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        store.Entry(message).State = EntityState.Detached;
        return true;
    }

    private async Task PublishReviewBatch(CancellationToken ct)
    {
        await using var scope = scopes.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDb>();
        if (!await db.ReviewOutbox.AnyAsync(message => message.PublishedAt == null, ct)) return;

        using var connect = CancellationTokenSource.CreateLinkedTokenSource(ct);
        connect.CancelAfter(BrokerTimeout);
        await using var connection = await broker.CreateConnectionAsync(connect.Token);
        await using var channel = await connection.CreateChannelAsync(new CreateChannelOptions(
            publisherConfirmationsEnabled: true, publisherConfirmationTrackingEnabled: true), connect.Token);
        await ReviewCommand.DeclareQueue(channel, connect.Token);

        for (var index = 0; index < BatchSize; index++)
            if (!await PublishNextReviewCommand(db, channel, ct)) break;
    }

    private static async Task<bool> PublishNextReviewCommand(AppDb db, IChannel channel, CancellationToken ct)
    {
        await using var transaction = await db.Database.BeginTransactionAsync(ct);
        var commands = await db.ReviewOutbox.FromSqlRaw("""
            SELECT * FROM document_review_outbox WHERE published_at IS NULL
            ORDER BY created_at, turn_id LIMIT 1 FOR UPDATE SKIP LOCKED
            """).ToListAsync(ct);
        if (commands.Count == 0) return false;

        var message = commands[0];
        var command = new ReviewCommand(message.MessageId, ReviewCommand.ReviewDocument,
            message.TurnId, message.ChatId, message.FileId);
        await PublishConfirmed(channel, ReviewCommand.QueueName, message.MessageId,
            JsonSerializer.SerializeToUtf8Bytes(command), ct);
        message.PublishedAt = DateTime.UtcNow;
        await db.SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        db.ChangeTracker.Clear();
        return true;
    }

    private static async Task PublishConfirmed(IChannel channel, string queue, Guid messageId, byte[] body,
        CancellationToken ct)
    {
        var properties = new BasicProperties
        {
            Persistent = true,
            ContentType = "application/json",
            MessageId = messageId.ToString("D"),
        };
        using var confirmation = CancellationTokenSource.CreateLinkedTokenSource(ct);
        confirmation.CancelAfter(BrokerTimeout);
        await channel.BasicPublishAsync("", queue, mandatory: true, properties, body, confirmation.Token);
    }

    private async Task Cleanup(CancellationToken ct)
    {
        await using var scope = scopes.CreateAsyncScope();
        var store = scope.ServiceProvider.GetRequiredService<KbStore>();
        var cutoff = DateTime.UtcNow - PublishedRetention;
        var db = scope.ServiceProvider.GetRequiredService<AppDb>();
        await db.ReviewOutbox.Where(message => message.PublishedAt < cutoff && message.Turn.Report != string.Empty)
            .ExecuteDeleteAsync(ct);
        await store.Outbox.Where(message => message.PublishedAt < cutoff).ExecuteDeleteAsync(ct);

        foreach (var id in files.OldOriginals(DateTime.UtcNow - CleanupInterval))
        {
            if (await store.DocumentExists(id, ct)) continue;
            await store.RemoveUnregisteredFile(id, ct);
        }
    }
}
