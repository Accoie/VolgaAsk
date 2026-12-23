using System.Text.Json;
using System.Text.Json.Serialization;

using Microsoft.EntityFrameworkCore;

using RabbitMQ.Client;
using RabbitMQ.Client.Events;

using VolgaAsk.Domain.Enums;
using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Outbox;

namespace VolgaAsk.Infrastructure.Messaging;

public sealed class ReviewResultConsumer(
    IServiceScopeFactory scopes,
    ConnectionFactory broker,
    ILogger<ReviewResultConsumer> logger) : BackgroundService
{
    private const string QueueName = "document_review_results";
    private const int DeliveryTimeoutMilliseconds = 30 * 60 * 1000;
    private static readonly TimeSpan s_reconnectDelay = TimeSpan.FromSeconds(5);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                await ConsumeReviewResultsAsync(stoppingToken);
            }
            catch (Exception error) when (!stoppingToken.IsCancellationRequested)
            {
                logger.LogWarning(error, "Соединение с очередью результатов проверки прервано");
            }

            await Task.Delay(s_reconnectDelay, stoppingToken);
        }
    }

    private async Task ConsumeReviewResultsAsync(CancellationToken cancellationToken)
    {
        using CancellationTokenSource deliveryLifetime = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        await using IConnection connection = await broker.CreateConnectionAsync(cancellationToken);
        await using IChannel channel = await connection.CreateChannelAsync(cancellationToken: cancellationToken);
        TaskCompletionSource disconnected = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        channel.ChannelShutdownAsync += (_, _) => StopConsumingResults();
        await PrepareReviewResultQueueAsync(channel, cancellationToken);
        AsyncEventingBasicConsumer consumer = new AsyncEventingBasicConsumer(channel);
        consumer.UnregisteredAsync += (_, _) => StopConsumingResults();
        consumer.ReceivedAsync += (_, delivery) => ReceiveReviewResultAsync(channel, delivery, deliveryLifetime.Token, StopConsumingResults);
        await channel.BasicConsumeAsync(QueueName, autoAck: false, consumer, cancellationToken);
        await disconnected.Task.WaitAsync(cancellationToken);

        Task StopConsumingResults()
        {
            deliveryLifetime.Cancel();
            disconnected.TrySetResult();
            return Task.CompletedTask;
        }
    }

    private static async Task PrepareReviewResultQueueAsync(IChannel channel, CancellationToken cancellationToken)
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
        await channel.BasicQosAsync(prefetchSize: 0, prefetchCount: 1, global: false, cancellationToken);
    }

    private async Task ReceiveReviewResultAsync(IChannel channel, BasicDeliverEventArgs delivery, CancellationToken cancellationToken, Func<Task> disconnect)
    {
        try
        {
            await ProcessDeliveryAsync(channel, delivery, cancellationToken);
        }
        catch (Exception error) when (!cancellationToken.IsCancellationRequested)
        {
            logger.LogWarning(error, "Результат проверки {MessageId} остался неподтверждённым", delivery.BasicProperties.MessageId);
            await disconnect();
        }
    }

    private async Task ProcessDeliveryAsync(IChannel channel, BasicDeliverEventArgs delivery, CancellationToken cancellationToken)
    {
        ReviewResult? result = null;
        try
        {
            result = JsonSerializer.Deserialize<ReviewResult>(delivery.Body.Span);
        }
        catch (JsonException)
        {
            // Повторная доставка не исправит формат результата.
        }

        if (result is null || !result.IsValid())
        {
            logger.LogWarning("Отклонён некорректный результат проверки документа");
            await channel.BasicRejectAsync(delivery.DeliveryTag, requeue: false, cancellationToken);
            return;
        }

        await SaveReportAsync(result, cancellationToken);
        await channel.BasicAckAsync(delivery.DeliveryTag, multiple: false, cancellationToken);
    }

    private async Task SaveReportAsync(ReviewResult result, CancellationToken cancellationToken)
    {
        await using AsyncServiceScope scope = scopes.CreateAsyncScope();
        ApplicationDbContext db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
        ReviewState state = result.Status == "completed" ? ReviewState.Completed : ReviewState.Failed;
        IQueryable<ReviewOutboxMessage> requests = db.ReviewOutbox
            .Where(message => message.MessageId == result.RequestId)
            .Where(message => message.ChatId == result.ChatId && message.FileId == result.FileId);

        await db.Turns
            .Where(turn => turn.Id == result.TurnId && turn.ReviewState == ReviewState.Pending)
            .Where(turn => turn.ChatId == result.ChatId && turn.FileId == result.FileId)
            .Where(turn => requests.Any(message => message.TurnId == turn.Id))
            .ExecuteUpdateAsync(
                update => update
                    .SetProperty(turn => turn.ReviewState, state)
                    .SetProperty(turn => turn.Report, result.Report),
                cancellationToken);
    }

    private sealed record ReviewResult(
        [property: JsonPropertyName("message_id")] Guid MessageId,
        [property: JsonPropertyName("request_id")] Guid RequestId,
        [property: JsonPropertyName("turn_id")] long TurnId,
        [property: JsonPropertyName("chat_id")] Guid ChatId,
        [property: JsonPropertyName("file_id")] Guid FileId,
        [property: JsonPropertyName("status")] string Status,
        [property: JsonPropertyName("report")] string Report)
    {
        public bool IsValid()
        {
            if (MessageId == Guid.Empty || RequestId == Guid.Empty)
            {
                return false;
            }

            if (ChatId == Guid.Empty || FileId == Guid.Empty)
            {
                return false;
            }

            if (TurnId <= 0 || string.IsNullOrWhiteSpace(Report))
            {
                return false;
            }

            return Status is "completed" or "failed";
        }
    }
}