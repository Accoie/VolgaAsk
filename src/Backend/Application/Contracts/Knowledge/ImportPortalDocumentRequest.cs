namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed record ImportPortalDocumentRequest(
    Guid CatalogId,
    DateOnly? Date = null,
    DateOnly? EffectiveDate = null,
    Guid[]? TargetIds = null);