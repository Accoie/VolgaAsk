using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Accounts;

namespace VolgaAsk.Domain.Repositories;

public interface IAccountAccessTransaction : IAsyncDisposable
{
    Task<AccountAccessChangeResult> CommitAccessChangeAsync(AccountAccessChange change, CancellationToken cancellationToken);
}