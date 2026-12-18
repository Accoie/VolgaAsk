namespace VolgaAsk;

public sealed record HistoryPage(ChatDraft? Draft, List<HistoryTurn> Turns);