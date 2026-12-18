namespace VolgaAsk;

public interface IAccessTransaction : IAsyncDisposable
{
    Task<AccessChange> CommitAsync(Guid actor, Account account, Role? role, CancellationToken cancellationToken);
}