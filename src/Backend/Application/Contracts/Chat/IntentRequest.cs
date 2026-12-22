using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record IntentRequest(
    string Question,
    ChatMode Mode,
    ConversationTurn[] History,
    ChatChoice? Choice,
    DialogState? DocumentState,
    string DocumentMessage,
    bool Paused,
    string RoutingQuestion,
    bool HasPreviousDocument);