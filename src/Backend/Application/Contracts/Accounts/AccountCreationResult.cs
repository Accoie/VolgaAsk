namespace VolgaAsk.Application.Contracts.Accounts;

public abstract record AccountCreationResult
{
    public sealed record Created(AccountSummary Account) : AccountCreationResult;

    public sealed record Invalid(string Reason) : AccountCreationResult;

    public sealed record Duplicate : AccountCreationResult;
}