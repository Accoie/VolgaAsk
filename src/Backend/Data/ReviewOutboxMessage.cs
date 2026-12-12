namespace VolgaAsk;

public sealed class ReviewOutboxMessage
{
    public Guid MessageId { get; init; } = Guid.NewGuid();
    public long TurnId { get; init; }
    public required Turn Turn { get; init; }
    public required Guid ChatId { get; init; }
    public required Guid FileId { get; init; }
    public DateTime CreatedAt { get; private set; }
    public DateTime? PublishedAt { get; set; }
}
