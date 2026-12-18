namespace VolgaAsk.Infrastructure.Persistence.Outbox;

public sealed class IndexingOutboxMessage : IOutboxEntry
{
    public const string IndexDocument = "index_document";
    public const string DeleteDocument = "delete_document";

    public Guid MessageId { get; init; } = Guid.NewGuid();

    public required string MessageType { get; init; }

    public required Guid DocumentId { get; init; }

    public DateTime CreatedAt { get; private set; } = DateTime.UtcNow;

    public DateTime? PublishedAt { get; set; }
}