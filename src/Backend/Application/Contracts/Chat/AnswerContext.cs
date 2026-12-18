namespace VolgaAsk;

public sealed record AnswerContext(ChatKey Chat, long? ParentId, HistoryEntry[] History);