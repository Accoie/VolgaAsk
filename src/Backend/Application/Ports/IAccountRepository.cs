namespace VolgaAsk;

public interface IAccountRepository
{
    Task<AccountPage> SearchAsync(AccountSearch search, CancellationToken cancellationToken);

    Task<AccountInfo?> FindSessionAsync(SessionKey key, AccountType type, CancellationToken cancellationToken);

    Task<Account?> FindAsync(Guid id, CancellationToken cancellationToken);

    Task<Account?> FindAsync(string login, CancellationToken cancellationToken);

    Task<AccountInfo> GetSummaryAsync(Account account, CancellationToken cancellationToken);

    Task<UserProfile> GetProfileAsync(AccountInfo owner, CancellationToken cancellationToken);

    Task<bool> TryCreateAsync(Account account, Role role, string name, CancellationToken cancellationToken);

    Task<IAccessTransaction> BeginAccessChangeAsync(CancellationToken cancellationToken);

    Task SaveAsync(CancellationToken cancellationToken);
}