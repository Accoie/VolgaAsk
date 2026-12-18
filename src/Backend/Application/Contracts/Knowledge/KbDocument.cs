namespace VolgaAsk;

public sealed record KbDocument(
    Guid Id,
    string Title,
    string Filename,
    DateOnly? Date,
    string Status,
    string? ErrorCode,
    bool OcrApplied,
    DateOnly? EffectiveDate,
    Guid[] TargetIds);