using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Infrastructure.Persistence.Profiles;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

public sealed class AccountReadRepository(ApplicationDbContext db) : IAccountReadRepository
{
    public Task<AccountPage> SearchAccountsAsync(AccountSearchCriteria search, CancellationToken cancellationToken)
    {
        return db.SearchAccountsAsync(search, cancellationToken);
    }

    public Task<AccountSummary?> FindActiveSessionAsync(AccountSessionKey key, AccountType type, CancellationToken cancellationToken)
    {
        return db.QueryAccounts(type)
            .Where(row => row.IsActive)
            .Where(row => row.Id == key.AccountId && row.SessionVersion == key.Version)
            .SelectSummaries()
            .SingleOrDefaultAsync(cancellationToken);
    }

    public Task<AccountSummary> GetAccountSummaryAsync(Account account, CancellationToken cancellationToken)
    {
        return db.GetAccountSummaryAsync(account, cancellationToken);
    }

    public Task<UserProfile> GetAccountProfileAsync(AccountSummary owner, CancellationToken cancellationToken)
    {
        return db.GetAccountProfileAsync(owner, cancellationToken);
    }
}