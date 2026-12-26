namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed record ImportPortalDocumentRequest(
    Guid CatalogDocumentId,
    DateOnly? Date = null,
    DateOnly? EffectiveDate = null,
    Guid[]? TargetIds = null,
    Guid? ReplacesId = null,
    string? ExpectedChecksum = null);