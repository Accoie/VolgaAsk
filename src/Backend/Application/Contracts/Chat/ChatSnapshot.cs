namespace VolgaAsk;

public sealed record ChatSnapshot(Chat Chat, List<HistoryEntry> Recent, Guid? PreviousFileId);