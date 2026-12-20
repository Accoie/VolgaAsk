namespace VolgaAsk;

public sealed record ChatProcessingLock(ChatKey Chat, Guid Token, DateTime ExpiresAt);