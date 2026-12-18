namespace VolgaAsk;

public abstract record AccountCreation
{
    public sealed record Created(AccountInfo Info) : AccountCreation;

    public sealed record Invalid(string Reason) : AccountCreation;

    public sealed record Duplicate : AccountCreation;
}