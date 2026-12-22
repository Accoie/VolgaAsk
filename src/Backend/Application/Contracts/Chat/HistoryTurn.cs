namespace VolgaAsk;

public sealed record HistoryTurn(
    long Id,
    string Question,
    string Answer,
    Guid? FileId,
    string? Title,
    string? Report,
    ReviewState ReviewState,
    bool Confirmation,
    AnswerSource[]? Sources);