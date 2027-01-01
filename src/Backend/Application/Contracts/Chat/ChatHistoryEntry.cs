using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record ChatHistoryEntry(
    long Id,
    string Question,
    string Answer,
    Guid? FileId,
    string? DocumentTitle,
    string? ReviewReport,
    ReviewState ReviewState,
    bool IsAwaitingConfirmation,
    AnswerSource[]? Sources,
    bool ShowTemplateCatalog = false);