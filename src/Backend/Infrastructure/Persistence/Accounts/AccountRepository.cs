using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

public sealed class AccountRepository(ApplicationDbContext db, AccountProfileWriter profiles) : IAccountRepository
{
    public Task<Account?> FindByIdAsync(Guid id, CancellationToken cancellationToken)
    {
        return db.Accounts.FindAsync([id], cancellationToken).AsTask();
    }

    public Task<Account?> FindByLoginAsync(string login, CancellationToken cancellationToken)
    {
        return db.Accounts.SingleOrDefaultAsync(account => account.Login == login, cancellationToken);
    }

    public async Task<bool> TryCreateAccountAsync(Account account, Role role, string name, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        db.Accounts.Add(account);
        try
        {
            await profiles.CreateProfileAsync(account, role, name, cancellationToken);
            await transaction.CommitAsync(cancellationToken);
            return true;
        }
        catch (DbUpdateException e) when (e.InnerException is Npgsql.PostgresException { SqlState: Npgsql.PostgresErrorCodes.UniqueViolation })
        {
            return false;
        }
    }

    public async Task<IAccountAccessTransaction> BeginAccessChangeAsync(CancellationToken cancellationToken)
    {
        IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        try
        {
            await PostgresTransactionLock.AcquireTransactionLockAsync(db, Guid.Empty, cancellationToken);
            db.ChangeTracker.Clear();
            return new AccountAccessTransaction(db, profiles, transaction);
        }
        catch
        {
            await transaction.DisposeAsync();
            throw;
        }
    }

    public Task SaveAccountChangesAsync(CancellationToken cancellationToken)
    {
        return db.SaveChangesAsync(cancellationToken);
    }
}