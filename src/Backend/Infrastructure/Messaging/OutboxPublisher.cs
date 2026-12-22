using System.Text.Json;

using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using RabbitMQ.Client;

using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Knowledge;
using VolgaAsk.Infrastructure.Persistence.Outbox;
using VolgaAsk.Infrastructure.Storage;

namespace VolgaAsk.Infrastructure.Messaging;

public sealed class OutboxPublisher(
    IServiceScopeFactory scopes,
    ConnectionFactory broker,
    ILogger<OutboxPublisher> logger) : BackgroundService
{
    private const string QueueName = "document_processing";
    private const int BatchSize = 32;
    private const int DeliveryTimeoutMilliseconds = 2 * 60 * 60 * 1000;
    private static readonly TimeSpan s_pollInterval = TimeSpan.FromSeconds(3);
    private static readonly TimeSpan s_brokerTimeout = TimeSpan.FromSeconds(15);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using PeriodicTimer timer = new(s_pollInterval);
        do
        {
            await PublishPendingAsync(stoppingToken);
        }
        while (await timer.WaitForNextTickAsync(stoppingToken));
    }

    private async Task PublishPendingAsync(CancellationToken cancellationToken)
    {
        try
        {
            await Task.WhenAll(PublishIndexingBatchAsync(cancellationToken), PublishReviewBatchAsync(cancellationToken));
        }
        catch (Exception error) when (!cancellationToken.IsCancellationRequested)
        {
            logger.LogWarning(error, "Публикация команд обработки отложена до следующего опроса");
        }
    }

    private async Task PublishIndexingBatchAsync(CancellationToken cancellationToken)
    {
        await using AsyncServiceScope scope = scopes.CreateAsyncScope();
        KnowledgeDbContext knowledgeDb = scope.ServiceProvider.GetRequiredService<KnowledgeDbContext>();
        if (!await knowledgeDb.Outbox.AnyAsync(message => message.PublishedAt == null, cancellationToken))
        {
            return;
        }

        await PublishBatchAsync(
            DeclareIndexingQueueAsync,
            (channel, token) => PublishNextIndexingCommandAsync(knowledgeDb, channel, token),
            cancellationToken);
    }

    private static async Task DeclareIndexingQueueAsync(IChannel channel, CancellationToken cancellationToken)
    {
        await channel.QueueDeclareAsync(
            QueueName,
            durable: true,
            exclusive: false,
            autoDelete: false,
            arguments: new Dictionary<string, object?>
            {
                ["x-single-active-consumer"] = true,
                ["x-consumer-timeout"] = DeliveryTimeoutMilliseconds,
            },
            cancellationToken: cancellationToken);
    }

    private static async Task<bool> PublishNextIndexingCommandAsync(KnowledgeDbContext knowledgeDb, IChannel channel, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await knowledgeDb.Database.BeginTransactionAsync(cancellationToken);
        IndexingOutboxMessage? message = await knowledgeDb.Outbox.AsNoTracking()
            .Where(row => row.PublishedAt == null).OrderBy(row => row.CreatedAt).ThenBy(row => row.MessageId).FirstOrDefaultAsync(cancellationToken);
        if (message == null || !await TryClaimOutboxMessageAsync(knowledgeDb.Outbox, message.MessageId, cancellationToken))
        {
            return false;
        }

        byte[] body = JsonSerializer.SerializeToUtf8Bytes(
            new
            {
                message_id = message.MessageId,
                message_type = message.MessageType,
                document_id = message.DocumentId,
                file_path = message.MessageType == IndexingOutboxMessage.IndexDocument ? PdfFileStorage.GetRelativePath(message.DocumentId) : null,
            });
        await PublishConfirmedAsync(channel, new Delivery(QueueName, message.MessageId, body), cancellationToken);
        await transaction.CommitAsync(cancellationToken);
        return true;
    }

    private async Task PublishReviewBatchAsync(CancellationToken cancellationToken)
    {
        await using AsyncServiceScope scope = scopes.CreateAsyncScope();
        ApplicationDbContext db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
        if (!await db.ReviewOutbox.AnyAsync(message => message.PublishedAt == null, cancellationToken))
        {
            return;
        }

        await PublishBatchAsync(
            DocumentReviewCommand.DeclareQueueAsync,
            (channel, token) => PublishNextReviewCommandAsync(db, channel, token),
            cancellationToken);
    }

    private async Task PublishBatchAsync(
        Func<IChannel, CancellationToken, Task> declareQueue,
        Func<IChannel, CancellationToken, Task<bool>> publishNext,
        CancellationToken cancellationToken)
    {
        using CancellationTokenSource connect = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        connect.CancelAfter(s_brokerTimeout);
        await using IConnection connection = await broker.CreateConnectionAsync(connect.Token);
        await using IChannel channel = await connection.CreateChannelAsync(
            new CreateChannelOptions(
                publisherConfirmationsEnabled: true,
                publisherConfirmationTrackingEnabled: true),
            connect.Token);
        await declareQueue(channel, connect.Token);

        for (int index = 0; index < BatchSize; index++)
        {
            if (!await publishNext(channel, cancellationToken))
            {
                break;
            }
        }
    }

    private static async Task<bool> PublishNextReviewCommandAsync(ApplicationDbContext db, IChannel channel, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        var pending = await db.ReviewOutbox.AsNoTracking()
            .Where(row => row.PublishedAt == null).OrderBy(row => row.CreatedAt).ThenBy(row => row.TurnId)
            .Select(row => new { Message = row, row.Turn.Revision }).FirstOrDefaultAsync(cancellationToken);
        if (pending == null || !await TryClaimOutboxMessageAsync(db.ReviewOutbox, pending.Message.MessageId, cancellationToken))
        {
            return false;
        }

        ReviewOutboxMessage message = pending.Message;
        DocumentReviewCommand command = new DocumentReviewCommand(
            message.MessageId,
            DocumentReviewCommand.ReviewDocument,
            message.TurnId,
            message.ChatId,
            message.FileId,
            pending.Revision?.AllowExternalReview == true);
        Delivery delivery = new(DocumentReviewCommand.QueueName, message.MessageId, JsonSerializer.SerializeToUtf8Bytes(command));
        await PublishConfirmedAsync(channel, delivery, cancellationToken);
        await transaction.CommitAsync(cancellationToken);
        return true;
    }

    // Отметка видна другим экземплярам только после подтверждения брокера и фиксации транзакции.
    private static async Task<bool> TryClaimOutboxMessageAsync<T>(DbSet<T> queue, Guid id, CancellationToken cancellationToken)
        where T : class, IOutboxEntry
    {
        int claimedMessageCount = await queue.Where(row => row.MessageId == id && row.PublishedAt == null)
            .ExecuteUpdateAsync(update => update.SetProperty(row => row.PublishedAt, DateTime.UtcNow), cancellationToken);
        return claimedMessageCount == 1;
    }

    private static async Task PublishConfirmedAsync(IChannel channel, Delivery delivery, CancellationToken cancellationToken)
    {
        BasicProperties properties = new BasicProperties
        {
            Persistent = true,
            ContentType = "application/json",
            MessageId = delivery.MessageId.ToString("D"),
        };
        using CancellationTokenSource confirmation = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        confirmation.CancelAfter(s_brokerTimeout);
        await channel.BasicPublishAsync("", delivery.Queue, mandatory: true, properties, delivery.Body, confirmation.Token);
    }

    private sealed record Delivery(string Queue, Guid MessageId, byte[] Body);
}