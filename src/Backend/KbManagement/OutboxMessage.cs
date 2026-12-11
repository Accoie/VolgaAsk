namespace VolgaAsk;

public sealed class OutboxMessage
{
    public const string IndexDocument = "index_document";
    public const string DeleteDocument = "delete_document";

    public Guid MessageId { get; init; } = Guid.NewGuid();
    public required string MessageType { get; init; }
    public required Guid DocumentId { get; init; }
    public DateTime CreatedAt { get; private set; }
    public DateTime? PublishedAt { get; set; }
}
