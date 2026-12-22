namespace VolgaAsk.Application.Contracts.Accounts;

public sealed record AccountSession(AccountSummary Account, int Version);