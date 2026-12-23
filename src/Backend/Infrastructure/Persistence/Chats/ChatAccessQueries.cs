using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

internal static class ChatAccessQueries
{
    internal static async Task<ChatOperationResult> ResolveWriteOutcomeAsync(
        this ApplicationDbContext db,
        ChatKey key,
        int affectedRowCount,
        CancellationToken cancellationToken)
    {
        if (affectedRowCount > 0)
        {
            return ChatOperationResult.Completed;
        }

        bool chatExists = await db.QueryOwnedChats(key.OwnerId).AnyAsync(chat => chat.Id == key.ChatId, cancellationToken);
        return chatExists ? ChatOperationResult.Busy : ChatOperationResult.Missing;
    }

    internal static IQueryable<Chat> QueryOwnedChats(this ApplicationDbContext db, Guid ownerId)
    {
        return db.Chats.Where(chat => chat.OwnerId == ownerId);
    }

    internal static IQueryable<Chat> QueryUnlockedChat(this ApplicationDbContext db, ChatKey key)
    {
        return db.QueryOwnedChats(key.OwnerId)
            .Where(chat => chat.Id == key.ChatId)
            .Where(chat => chat.ProcessingToken == null || chat.ProcessingUntil < DateTime.UtcNow);
    }

    internal static IQueryable<Chat> QueryChatWithWriteLock(this ApplicationDbContext db, ChatWriteLock writeLock)
    {
        return db.QueryOwnedChats(writeLock.Chat.OwnerId)
            .Where(chat => chat.Id == writeLock.Chat.ChatId && chat.ProcessingToken == writeLock.Token);
    }
}