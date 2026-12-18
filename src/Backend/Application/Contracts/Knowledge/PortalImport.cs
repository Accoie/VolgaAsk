namespace VolgaAsk;

public sealed record PortalImport(
    Guid CatalogId,
    DateOnly? Date = null,
    DateOnly? EffectiveDate = null,
    Guid[]? TargetIds = null);