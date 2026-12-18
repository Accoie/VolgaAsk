namespace VolgaAsk;

public readonly record struct SessionKey(Guid AccountId, int Version);