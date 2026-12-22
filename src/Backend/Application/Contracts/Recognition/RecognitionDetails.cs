namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognitionDetails(
    Guid Id,
    string Title,
    DateTimeOffset CreatedAt,
    List<RecognizedField> Fields,
    SourceDetails? Source = null);