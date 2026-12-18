namespace VolgaAsk;

public sealed record HistoryWindow(int Limit = 40, long? Before = null);