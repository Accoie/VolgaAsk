using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Ports.Chats;

public interface IChatWriteLockRepository
{
    Task<ChatOperationResult> AcquireWriteLockAsync(ChatWriteLock writeLock, CancellationToken cancellationToken);

    Task ReleaseWriteLockAsync(ChatWriteLock writeLock);
}