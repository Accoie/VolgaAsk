namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed record KnowledgeItem
{
    public required Guid Id { get; init; }

    public required string Title { get; init; }

    public required string Filename { get; init; }

    public bool FromPortal { get; init; }

    public bool CanImport { get; init; }

    public Guid? CatalogDocumentId { get; init; }

    public string? UpdateChecksum { get; init; }

    public bool OtherCopy { get; init; }

    public DateOnly? Date { get; init; }

    public DateOnly? EffectiveDate { get; init; }

    public string? Status { get; init; }

    public string? ErrorCode { get; init; }

    public string[] TargetTitles { get; init; } = [];
}