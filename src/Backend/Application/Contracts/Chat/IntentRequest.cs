namespace VolgaAsk;

public sealed record IntentRequest(
    string Question,
    ChatMode Mode,
    HistoryEntry[] History,
    ChatChoice? Choice,
    DialogState? DocumentState,
    string DocumentMessage,
    bool Paused,
    string RoutingQuestion,
    bool HasPreviousDocument);