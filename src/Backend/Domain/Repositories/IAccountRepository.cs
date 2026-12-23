using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.ValueObjects.Accounts;

namespace VolgaAsk.Domain.Repositories;

public interface IAccountRepository
{
    Task<Account?> FindByIdAsync(Guid id, CancellationToken cancellationToken);

    Task<Account?> FindByLoginAsync(string login, CancellationToken cancellationToken);

    Task<bool> TryCreateAccountAsync(Account account, ProfileRegistration profile, CancellationToken cancellationToken);

    Task<IAccountAccessTransaction> BeginAccessChangeAsync(CancellationToken cancellationToken);

    Task SaveAccountChangesAsync(CancellationToken cancellationToken);
}