namespace VolgaAsk;

public interface IChatRepository
{
    Task<DocumentSession?> FindRevisionAsync(Guid chatId, Guid fileId, CancellationToken cancellationToken);

    Task CommitAsync(CancellationToken cancellationToken);

    Task CleanupUncommittedAsync(Guid chatId, Guid fileId);
}