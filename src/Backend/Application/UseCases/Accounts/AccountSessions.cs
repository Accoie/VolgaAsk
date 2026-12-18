namespace VolgaAsk;

public sealed class AccountSessions(IAccountRepository accounts, IPasswordService passwords)
{
    private AccountInfo? _current;

    public AccountInfo GetCurrentAccount(Guid id)
    {
        if (_current is null || _current.Id != id)
        {
            throw new InvalidOperationException("Сеанс пользователя не подтверждён.");
        }

        return _current;
    }

    public Task<UserProfile> GetProfileAsync(Guid id, CancellationToken cancellationToken)
    {
        return accounts.GetProfileAsync(GetCurrentAccount(id), cancellationToken);
    }

    public async Task<AccountSession?> SignInAsync(Credentials credentials, CancellationToken cancellationToken)
    {
        Account? account = await accounts.FindAsync(credentials.Login, cancellationToken);
        if (account is null || !account.Authenticate(credentials.Password, passwords))
        {
            return null;
        }

        await accounts.SaveAsync(cancellationToken);
        AccountInfo summary = await accounts.GetSummaryAsync(account, cancellationToken);
        return new AccountSession(summary, account.SessionVersion);
    }

    public async Task<AccountSession?> ValidateAsync(SessionKey key, AccountType type, CancellationToken cancellationToken)
    {
        _current = await accounts.FindSessionAsync(key, type, cancellationToken);
        if (_current is null)
        {
            // После смены роли тип профиля в cookie может устареть.
            AccountType alternate = type == AccountType.Student ? AccountType.Employee : AccountType.Student;
            _current = await accounts.FindSessionAsync(key, alternate, cancellationToken);
        }

        if (_current is null)
        {
            return null;
        }

        return new AccountSession(_current, key.Version);
    }
}