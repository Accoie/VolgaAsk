using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Domain.Repositories;

public interface IAccountAccessTransaction : IAsyncDisposable
{
    Task<AccountAccessChangeResult> CommitAccessChangeAsync(Guid administratorId, Account account, Role? role, CancellationToken cancellationToken);
}