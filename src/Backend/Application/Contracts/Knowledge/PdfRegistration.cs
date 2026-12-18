namespace VolgaAsk;

public sealed record PdfRegistration(
    Guid Id,
    string Title,
    string Filename,
    string Checksum,
    DateOnly? Date,
    DateOnly? EffectiveDate,
    Guid[]? TargetIds,
    PortalDocument? Catalog = null);