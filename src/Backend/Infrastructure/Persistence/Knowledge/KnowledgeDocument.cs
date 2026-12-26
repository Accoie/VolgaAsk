namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

internal sealed class KnowledgeDocument
{
    public const string Queued = "queued";
    public const string Ready = "ready";
    public const string Failed = "failed";
    public const string Deleting = "deleting";

    public Guid Id { get; set; }

    public string Title { get; set; } = "";

    public string Filename { get; set; } = "";

    public string Checksum { get; set; } = "";

    public string? Source { get; set; }

    public string Status { get; set; } = "";

    public string? ErrorCode { get; set; }

    public DateTime CreatedAt { get; set; }

    public bool OcrApplied { get; set; }

    public DateOnly? DocumentDate { get; set; }

    public DateOnly? EffectiveDate { get; set; }

    public Guid? CatalogDocumentId { get; set; }
}