namespace VolgaAsk;

public record ChatTurn(
    long Id,
    Guid ChatId,
    string Question,
    string Answer,
    Guid? FileId,
    string? DocumentTitle,
    string? Report,
    ReviewState ReviewState,
    bool AwaitingConfirmation,
    bool AwaitingIntent,
    ChatOption[] Options,
    ChatSource[] Sources,
    Guid? ActiveFileId);