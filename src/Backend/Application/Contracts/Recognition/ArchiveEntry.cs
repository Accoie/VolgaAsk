namespace VolgaAsk;

public sealed record ArchiveEntry(
    Guid Id,
    TemplateVersion Template,
    DateTimeOffset CreatedAt,
    Dictionary<string, FieldValue> Values,
    SourceDetails? Source = null);