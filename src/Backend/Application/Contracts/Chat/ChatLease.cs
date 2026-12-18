namespace VolgaAsk;

public sealed record ChatLease(ChatKey Chat, Guid Token, DateTime Until);