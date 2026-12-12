using System.Text.Json.Serialization;
using RabbitMQ.Client;

namespace VolgaAsk;

internal sealed record ReviewCommand(
    [property: JsonPropertyName("message_id")] Guid MessageId,
    [property: JsonPropertyName("message_type")] string MessageType,
    [property: JsonPropertyName("turn_id")] long TurnId,
    [property: JsonPropertyName("chat_id")] Guid ChatId,
    [property: JsonPropertyName("file_id")] Guid FileId)
{
    public const string QueueName = "document_review";
    public const string ReviewDocument = "review_document";
    private const int DeliveryTimeoutMilliseconds = 30 * 60 * 1000;

    public static Task DeclareQueue(IChannel channel, CancellationToken ct) => channel.QueueDeclareAsync(
        QueueName, durable: true, exclusive: false, autoDelete: false,
        arguments: new Dictionary<string, object?>
        {
            ["x-single-active-consumer"] = true,
            ["x-consumer-timeout"] = DeliveryTimeoutMilliseconds,
        }, cancellationToken: ct);
}
