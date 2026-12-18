using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Infrastructure.Persistence.Profiles;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

public sealed class AccountRepository(ApplicationDbContext db, AccountProfileWriter profiles) : IAccountRepository
{
    public Task<AccountPage> SearchAsync(AccountSearch search, CancellationToken cancellationToken)
    {
        return db.SearchAccountsAsync(search, cancellationToken);
    }

    public Task<AccountInfo?> FindSessionAsync(SessionKey key, AccountType type, CancellationToken cancellationToken)
    {
        return db.QueryAccounts(type)
            .Where(row => row.Id == key.AccountId && row.IsActive && row.SessionVersion == key.Version)
            .SelectSummaries()
            .SingleOrDefaultAsync(cancellationToken);
    }

    public Task<Account?> FindAsync(Guid id, CancellationToken cancellationToken)
    {
        return db.Accounts.FindAsync([id], cancellationToken).AsTask();
    }

    public Task<Account?> FindAsync(string login, CancellationToken cancellationToken)
    {
        return db.Accounts.SingleOrDefaultAsync(account => account.Login == login, cancellationToken);
    }

    public Task<AccountInfo> GetSummaryAsync(Account account, CancellationToken cancellationToken)
    {
        return db.GetSummaryAsync(account, cancellationToken);
    }

    public Task<UserProfile> GetProfileAsync(AccountInfo owner, CancellationToken cancellationToken)
    {
        return db.GetProfileAsync(owner, cancellationToken);
    }

    public async Task<bool> TryCreateAsync(Account account, Role role, string name, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        db.Accounts.Add(account);
        try
        {
            await profiles.CreateAsync(account, role, name, cancellationToken);
            await transaction.CommitAsync(cancellationToken);
            return true;
        }
        catch (DbUpdateException e) when (e.InnerException is Npgsql.PostgresException { SqlState: Npgsql.PostgresErrorCodes.UniqueViolation })
        {
            return false;
        }
    }

    public async Task<IAccessTransaction> BeginAccessChangeAsync(CancellationToken cancellationToken)
    {
        IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        try
        {
            await PostgresTransactionLock.AcquireAsync(db, Guid.Empty, cancellationToken);
            db.ChangeTracker.Clear();
            return new AccountAccessTransaction(db, profiles, transaction);
        }
        catch
        {
            await transaction.DisposeAsync();
            throw;
        }
    }

    public Task SaveAsync(CancellationToken cancellationToken)
    {
        return db.SaveChangesAsync(cancellationToken);
    }
}