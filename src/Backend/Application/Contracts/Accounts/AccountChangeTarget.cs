namespace VolgaAsk.Application.Contracts.Accounts;

public sealed record AccountChangeTarget(Guid AdministratorId, Guid AccountId);