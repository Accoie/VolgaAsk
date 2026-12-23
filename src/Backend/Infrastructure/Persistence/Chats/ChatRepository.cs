using Microsoft.EntityFrameworkCore;

using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class ChatRepository(ApplicationDbContext db) : IChatRepository
{
    public async Task AddChatAsync(Chat chat, CancellationToken cancellationToken)
    {
        db.Chats.Add(chat);
        await db.SaveChangesAsync(cancellationToken);
    }

    public async Task<ChatOperationResult> DeleteChatAsync(ChatKey key, CancellationToken cancellationToken)
    {
        int deletedChatCount = await db.QueryUnlockedChat(key).ExecuteDeleteAsync(cancellationToken);
        return await db.ResolveWriteOutcomeAsync(key, deletedChatCount, cancellationToken);
    }

    public Task<DocumentSession?> FindActiveDocumentRevisionAsync(Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        return db.Turns.Where(turn => turn.ChatId == chatId && turn.FileId == fileId)
            .Where(turn => db.Chats.Any(chat => chat.Id == chatId && chat.ActiveFileId == turn.FileId))
            .Select(turn => turn.Revision).SingleOrDefaultAsync(cancellationToken);
    }

    public Task SaveChatChangesAsync(CancellationToken cancellationToken)
    {
        return db.SaveChangesAsync(cancellationToken);
    }
}