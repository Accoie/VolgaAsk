using VolgaAsk.Application.Contracts.Accounts;

namespace VolgaAsk.Application.Services.Accounts;

public sealed class CurrentAccountContext
{
    private AccountSummary? _account;

    public AccountSummary GetRequiredAccount(Guid accountId)
    {
        if (_account is null || _account.Id != accountId)
        {
            throw new InvalidOperationException("Сеанс пользователя не подтверждён.");
        }

        return _account;
    }

    internal void SetValidatedAccount(AccountSummary? account)
    {
        _account = account;
    }
}