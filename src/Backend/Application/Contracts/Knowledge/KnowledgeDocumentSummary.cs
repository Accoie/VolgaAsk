namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed record KnowledgeDocumentSummary(
    Guid Id,
    string Title,
    string Filename,
    DateOnly? Date,
    string Status,
    string? ErrorCode,
    bool OcrApplied,
    DateOnly? EffectiveDate,
    Guid[] TargetIds);