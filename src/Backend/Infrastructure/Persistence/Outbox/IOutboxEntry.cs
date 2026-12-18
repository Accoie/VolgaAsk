namespace VolgaAsk.Infrastructure.Persistence.Outbox;

internal interface IOutboxEntry
{
    Guid MessageId { get; }

    DateTime? PublishedAt { get; }
}