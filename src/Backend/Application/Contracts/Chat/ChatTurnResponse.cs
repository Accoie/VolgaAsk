using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public record ChatTurnResponse(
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
    Guid? ActiveFileId,
    bool ShowTemplateCatalog = false,
    bool AwaitingCancellation = false);