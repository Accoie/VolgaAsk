namespace VolgaAsk.Domain.ValueObjects.Knowledge;

public sealed record KnowledgeDocumentRegistration(
    Guid Id,
    string Title,
    string Filename,
    string Checksum,
    DateOnly? Date,
    DateOnly? EffectiveDate,
    Guid[]? TargetIds,
    PortalDocument? Catalog = null,
    Guid? ReplacesId = null);