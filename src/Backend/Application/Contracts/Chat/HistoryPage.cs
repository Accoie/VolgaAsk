namespace VolgaAsk;

public sealed record HistoryPage(ChatDraft? Draft, Guid? ActiveFileId, List<HistoryTurn> Turns);