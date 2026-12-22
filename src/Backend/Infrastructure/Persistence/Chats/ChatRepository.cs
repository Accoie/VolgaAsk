using Microsoft.EntityFrameworkCore;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class ChatRepository(
    ApplicationDbContext db,
    IDocumentFiles files,
    ChatSettings settings,
    ILogger<ChatRepository> logger) : IChatHistory, IChatProcessing, IChatRepository
{
    public Task<List<ChatInfo>> ListAsync(Guid owner, ListWindow window, CancellationToken cancellationToken)
    {
        IQueryable<Chat> chats = QueryOwnedChats(owner);
        if (!string.IsNullOrWhiteSpace(window.Search))
        {
            string pattern = SearchPattern.Contains(window.Search);
            chats = chats.Where(chat => EF.Functions.ILike(chat.Title, pattern, SearchPattern.Escape));
        }

        return chats.OrderByDescending(chat => chat.UpdatedAt).ThenByDescending(chat => chat.Id)
            .Skip(window.Offset).Take(window.Limit)
            .Select(chat => new ChatInfo(chat.Id, chat.Title, chat.UpdatedAt)).ToListAsync(cancellationToken);
    }

    public async Task AddAsync(Chat chat, CancellationToken cancellationToken)
    {
        db.Chats.Add(chat);
        await db.SaveChangesAsync(cancellationToken);
    }

    public async Task<HistoryPage?> FindHistoryAsync(ChatKey key, HistoryWindow page, CancellationToken cancellationToken)
    {
        IQueryable<Chat> owned = QueryOwnedChats(key.Owner).Where(chat => chat.Id == key.Id);
        return await owned.Select(chat => new HistoryPage(
            page.Before == null ? chat.Draft : null,
            page.Before == null && chat.Draft == null ? chat.ActiveFileId : null,
            chat.Turns.Where(turn => page.Before == null || turn.Id < page.Before)
                .OrderByDescending(turn => turn.Id).Take(page.Limit)
                .Select(turn => new HistoryTurn(
                    turn.Id,
                    turn.Question,
                    turn.Answer,
                    turn.FileId,
                    turn.DocumentTitle,
                    turn.Report,
                    turn.ReviewState,
                    turn.AwaitingConfirmation,
                    turn.Sources)).ToList())).SingleOrDefaultAsync(cancellationToken);
    }

    public async Task<ChatOutcome> DeleteAsync(ChatKey key, CancellationToken cancellationToken)
    {
        int deleted = await QueryAvailableChat(key.Owner, key.Id).ExecuteDeleteAsync(cancellationToken);
        return await ResolveOutcomeAsync(key, deleted, cancellationToken);
    }

    public async Task<ChatOutcome> AcquireAsync(ChatProcessingLock processingLock, CancellationToken cancellationToken)
    {
        ChatKey key = processingLock.Chat;
        int acquired = await QueryAvailableChat(key.Owner, key.Id).ExecuteUpdateAsync(
            update => update.SetProperty(chat => chat.ProcessingToken, processingLock.Token)
                .SetProperty(chat => chat.ProcessingUntil, processingLock.ExpiresAt),
            cancellationToken);
        return await ResolveOutcomeAsync(key, acquired, cancellationToken);
    }

    public Task<ChatSnapshot> LoadAsync(ChatProcessingLock processingLock, CancellationToken cancellationToken)
    {
        return QueryLockedChat(processingLock)
            .Select(chat => new ChatSnapshot(
                chat,
                chat.Turns.Where(turn => turn.Kind != QuestionKind.SmallTalk && turn.Kind != QuestionKind.SourceRequest)
                    .OrderByDescending(turn => turn.Id).Take(settings.HistoryLimit)
                    .Select(turn => new HistoryEntry(
                        turn.Id,
                        turn.Question,
                        turn.Answer,
                        turn.AwaitingConfirmation ? null : turn.Kind,
                        turn.ParentTurnId)).ToList(),
                chat.Turns.Max(turn => (long?)turn.Id)))
            .SingleAsync(cancellationToken);
    }

    public Task ReleaseAsync(ChatProcessingLock processingLock)
    {
        return QueryLockedChat(processingLock).ExecuteUpdateAsync(
            update => update.SetProperty(chat => chat.ProcessingToken, (Guid?)null)
                .SetProperty(chat => chat.ProcessingUntil, (DateTime?)null),
            CancellationToken.None);
    }

    public Task<DocumentSession?> FindRevisionAsync(Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        return db.Turns.Where(turn => turn.ChatId == chatId && turn.FileId == fileId &&
            db.Chats.Any(chat => chat.Id == chatId && chat.ActiveFileId == turn.FileId))
            .Select(turn => turn.Revision).SingleOrDefaultAsync(cancellationToken);
    }

    public Task CommitAsync(CancellationToken cancellationToken)
    {
        return db.SaveChangesAsync(cancellationToken);
    }

    public async Task CleanupUncommittedAsync(Guid chatId, Guid fileId)
    {
        try
        {
            // После обрыва соединения результат фиксации может быть неизвестен.
            bool saved = await db.Turns.AsNoTracking().AnyAsync(turn => turn.ChatId == chatId && turn.FileId == fileId);
            if (!saved)
            {
                files.Delete(chatId, fileId);
            }
        }
        catch (Exception error)
        {
            logger.LogWarning(error, "Не удалось проверить сохранение DOCX {FileId}. Файл оставлен на диске", fileId);
        }
    }

    private async Task<ChatOutcome> ResolveOutcomeAsync(ChatKey key, int changed, CancellationToken cancellationToken)
    {
        if (changed > 0)
        {
            return ChatOutcome.Completed;
        }

        bool exists = await QueryOwnedChats(key.Owner).AnyAsync(chat => chat.Id == key.Id, cancellationToken);
        return exists ? ChatOutcome.Busy : ChatOutcome.Missing;
    }

    private IQueryable<Chat> QueryOwnedChats(Guid owner)
    {
        return db.Chats.Where(chat => chat.OwnerId == owner);
    }

    private IQueryable<Chat> QueryAvailableChat(Guid owner, Guid id)
    {
        return QueryOwnedChats(owner).Where(chat => chat.Id == id && (chat.ProcessingToken == null || chat.ProcessingUntil < DateTime.UtcNow));
    }

    private IQueryable<Chat> QueryLockedChat(ChatProcessingLock processingLock)
    {
        return QueryOwnedChats(processingLock.Chat.Owner)
            .Where(chat => chat.Id == processingLock.Chat.Id && chat.ProcessingToken == processingLock.Token);
    }
}