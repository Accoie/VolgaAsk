using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Ports.Accounts;

public interface IAccountReadRepository
{
    Task<AccountPage> SearchAccountsAsync(AccountSearchCriteria search, CancellationToken cancellationToken);

    Task<AccountSummary?> FindActiveSessionAsync(AccountSessionKey key, AccountType type, CancellationToken cancellationToken);

    Task<AccountSummary> GetAccountSummaryAsync(Account account, CancellationToken cancellationToken);

    Task<UserProfile> GetAccountProfileAsync(AccountSummary owner, CancellationToken cancellationToken);
}