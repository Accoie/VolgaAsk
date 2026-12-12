using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.EntityFrameworkCore;
using RabbitMQ.Client;
using RabbitMQ.Client.Events;

namespace VolgaAsk;

public sealed class ReviewResultConsumer(IServiceScopeFactory scopes, ConnectionFactory broker,
    ILogger<ReviewResultConsumer> logger) : BackgroundService
{
    private const string QueueName = "document_review_results";
    private const int DeliveryTimeoutMilliseconds = 30 * 60 * 1000;
    private static readonly TimeSpan ReconnectDelay = TimeSpan.FromSeconds(5);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                await Consume(stoppingToken);
            }
            catch (Exception error) when (!stoppingToken.IsCancellationRequested)
            {
                logger.LogWarning(error, "Соединение с очередью результатов проверки прервано");
            }
            await Task.Delay(ReconnectDelay, stoppingToken);
        }
    }

    private async Task Consume(CancellationToken stoppingToken)
    {
        using var deliveryLifetime = CancellationTokenSource.CreateLinkedTokenSource(stoppingToken);
        await using var connection = await broker.CreateConnectionAsync(stoppingToken);
        await using var channel = await connection.CreateChannelAsync(cancellationToken: stoppingToken);
        var disconnected = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        channel.ChannelShutdownAsync += (_, _) => EndConsumption();
        await channel.QueueDeclareAsync(QueueName, durable: true, exclusive: false, autoDelete: false,
            arguments: new Dictionary<string, object?>
            {
                ["x-single-active-consumer"] = true,
                ["x-consumer-timeout"] = DeliveryTimeoutMilliseconds,
            }, cancellationToken: stoppingToken);
        await channel.BasicQosAsync(prefetchSize: 0, prefetchCount: 1, global: false, stoppingToken);

        var consumer = new AsyncEventingBasicConsumer(channel);
        consumer.UnregisteredAsync += (_, _) => EndConsumption();
        consumer.ReceivedAsync += async (_, delivery) =>
        {
            try
            {
                await ProcessDelivery(channel, delivery, deliveryLifetime.Token);
            }
            catch (Exception error) when (!deliveryLifetime.IsCancellationRequested)
            {
                logger.LogWarning(error, "Результат проверки {MessageId} остался неподтверждённым", delivery.BasicProperties.MessageId);
                await EndConsumption();
            }
        };
        await channel.BasicConsumeAsync(QueueName, autoAck: false, consumer, stoppingToken);
        await disconnected.Task.WaitAsync(stoppingToken);

        Task EndConsumption()
        {
            deliveryLifetime.Cancel();
            disconnected.TrySetResult();
            return Task.CompletedTask;
        }
    }

    private async Task ProcessDelivery(IChannel channel, BasicDeliverEventArgs delivery, CancellationToken ct)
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
            await channel.BasicRejectAsync(delivery.DeliveryTag, requeue: false, ct);
            return;
        }

        await SaveReport(result, ct);
        await channel.BasicAckAsync(delivery.DeliveryTag, multiple: false, ct);
    }

    private async Task SaveReport(ReviewResult result, CancellationToken ct)
    {
        await using var scope = scopes.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDb>();
        await db.Turns.Where(turn => turn.Id == result.TurnId && turn.ChatId == result.ChatId &&
                turn.FileId == result.FileId && turn.Report == string.Empty &&
                db.ReviewOutbox.Any(message => message.MessageId == result.RequestId && message.TurnId == turn.Id &&
                    message.ChatId == result.ChatId && message.FileId == result.FileId))
            .ExecuteUpdateAsync(update => update.SetProperty(turn => turn.Report, result.Report), ct);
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
        public bool IsValid() => TurnId > 0 && MessageId != Guid.Empty && RequestId != Guid.Empty &&
            ChatId != Guid.Empty && FileId != Guid.Empty && Status is "completed" or "failed" &&
            !string.IsNullOrWhiteSpace(Report);
    }
}
