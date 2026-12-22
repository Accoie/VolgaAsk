namespace VolgaAsk.Application.Contracts.Accounts;

public readonly record struct AccountSessionKey(Guid AccountId, int Version);