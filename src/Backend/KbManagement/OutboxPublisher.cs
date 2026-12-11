using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using RabbitMQ.Client;

namespace VolgaAsk;

public sealed class OutboxPublisher(IServiceScopeFactory scopes, IConfiguration configuration, KbFiles files,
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
            try { await PublishBatch(stoppingToken); }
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

    private async Task PublishBatch(CancellationToken ct)
    {
        await using var scope = scopes.CreateAsyncScope();
        var store = scope.ServiceProvider.GetRequiredService<KbStore>();
        if (!await store.Outbox.AnyAsync(message => message.PublishedAt == null, ct)) return;

        var factory = new ConnectionFactory
        {
            HostName = configuration["RABBITMQ_HOST"] ?? "rabbitmq",
            Port = configuration.GetValue("RABBITMQ_PORT", 5672),
            UserName = configuration["RABBITMQ_USER"] ?? throw new InvalidOperationException("Set RABBITMQ_USER."),
            Password = configuration["RABBITMQ_PASSWORD"] ?? throw new InvalidOperationException("Set RABBITMQ_PASSWORD."),
            RequestedConnectionTimeout = BrokerTimeout,
            AutomaticRecoveryEnabled = false
        };
        using var connect = CancellationTokenSource.CreateLinkedTokenSource(ct);
        connect.CancelAfter(BrokerTimeout);
        await using var connection = await factory.CreateConnectionAsync(connect.Token);
        await using var channel = await connection.CreateChannelAsync(new CreateChannelOptions(
            publisherConfirmationsEnabled: true, publisherConfirmationTrackingEnabled: true), connect.Token);
        await channel.QueueDeclareAsync(QueueName, durable: true, exclusive: false, autoDelete: false,
            arguments: new Dictionary<string, object?>
            {
                ["x-single-active-consumer"] = true,
                ["x-consumer-timeout"] = DeliveryTimeoutMilliseconds,
            }, cancellationToken: connect.Token);

        for (var index = 0; index < BatchSize; index++)
            if (!await PublishNext(store, channel, ct)) break;
    }

    private static async Task<bool> PublishNext(KbStore store, IChannel channel, CancellationToken ct)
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
        var properties = new BasicProperties
        {
            Persistent = true,
            ContentType = "application/json",
            MessageId = message.MessageId.ToString("D"),
        };
        using var confirmation = CancellationTokenSource.CreateLinkedTokenSource(ct);
        confirmation.CancelAfter(BrokerTimeout);
        await channel.BasicPublishAsync("", QueueName, mandatory: true, properties, body, confirmation.Token);
        message.PublishedAt = DateTime.UtcNow;
        await store.SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        store.Entry(message).State = EntityState.Detached;
        return true;
    }

    private async Task Cleanup(CancellationToken ct)
    {
        await using var scope = scopes.CreateAsyncScope();
        var store = scope.ServiceProvider.GetRequiredService<KbStore>();
        var cutoff = DateTime.UtcNow - PublishedRetention;
        await store.Outbox.Where(message => message.PublishedAt < cutoff).ExecuteDeleteAsync(ct);

        foreach (var id in files.OldOriginals(DateTime.UtcNow - CleanupInterval))
        {
            if (await store.DocumentExists(id, ct)) continue;
            await store.RemoveUnregisteredFile(id, ct);
        }
    }
}
