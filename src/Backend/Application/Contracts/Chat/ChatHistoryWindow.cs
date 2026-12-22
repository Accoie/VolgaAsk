namespace VolgaAsk.Application.Contracts.Chat;

public sealed record ChatHistoryWindow(int Limit = 40, long? Before = null);