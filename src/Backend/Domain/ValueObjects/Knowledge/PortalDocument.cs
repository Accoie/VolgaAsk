namespace VolgaAsk.Domain.ValueObjects.Knowledge;

public sealed record PortalDocument(
    Guid Id,
    string Url,
    string Title,
    string Filename,
    string? Checksum,
    bool InLibrary,
    bool OtherCopy);