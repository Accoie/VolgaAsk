using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognitionArchiveEntry(
    Guid Id,
    TemplateVersion Template,
    DateTimeOffset CreatedAt,
    Dictionary<string, FieldValue> Values,
    SourceDetails? Source = null);