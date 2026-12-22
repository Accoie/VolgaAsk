using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class ChatWriteLockRepository(ApplicationDbContext db) : IChatWriteLockRepository
{
    public async Task<ChatOperationResult> AcquireWriteLockAsync(
        ChatWriteLock writeLock,
        CancellationToken cancellationToken)
    {
        ChatKey key = writeLock.Chat;
        int lockedChatCount = await db.QueryUnlockedChat(key).ExecuteUpdateAsync(
            update => update.SetProperty(chat => chat.ProcessingToken, writeLock.Token)
                .SetProperty(chat => chat.ProcessingUntil, writeLock.ExpiresAt),
            cancellationToken);
        return await db.ResolveWriteOutcomeAsync(key, lockedChatCount, cancellationToken);
    }

    public Task ReleaseWriteLockAsync(ChatWriteLock writeLock)
    {
        return db.QueryChatWithWriteLock(writeLock).ExecuteUpdateAsync(
            update => update.SetProperty(chat => chat.ProcessingToken, (Guid?)null)
                .SetProperty(chat => chat.ProcessingUntil, (DateTime?)null),
            CancellationToken.None);
    }
}