using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record DirectReplyRoute(ChatDraft Draft, string Answer, QuestionKind? TurnKind = null)
    : ChatRoute(Draft, TurnKind);