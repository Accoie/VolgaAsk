namespace VolgaAsk;

public sealed record HistoryTurn(
    long Id,
    string Question,
    string Answer,
    Guid? FileId,
    string? Title,
    string? Report,
    bool Confirmation,
    AnswerSource[]? Sources);