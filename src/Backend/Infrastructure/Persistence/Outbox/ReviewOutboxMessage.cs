using VolgaAsk.Domain.Entities;

namespace VolgaAsk.Infrastructure.Persistence.Outbox;

public sealed class ReviewOutboxMessage : IOutboxEntry
{
    public Guid MessageId { get; init; } = Guid.NewGuid();

    public long TurnId { get; init; }

    public required Turn Turn { get; init; }

    public required Guid ChatId { get; init; }

    public required Guid FileId { get; init; }

    public DateTime CreatedAt { get; private set; } = DateTime.UtcNow;

    public DateTime? PublishedAt { get; set; }
}