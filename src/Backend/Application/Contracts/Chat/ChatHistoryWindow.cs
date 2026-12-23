namespace VolgaAsk.Application.Contracts.Chat;

public sealed record ChatHistoryWindow(int Limit = PaginationOptions.HistoryLimit, long? Before = null);