using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class OrphanedDocumentCleanup(
    ApplicationDbContext db,
    IGeneratedDocumentStorage documentStorage,
    ChatSettings settings,
    ILogger<OrphanedDocumentCleanup> logger) : IOrphanedDocumentCleanup
{
    public async Task RemoveUnreferencedDocumentAsync(ChatFileKey key)
    {
        try
        {
            // После обрыва соединения результат фиксации может быть неизвестен.
            bool isFileReferenced = await db.Turns.AsNoTracking().AnyAsync(turn => turn.ChatId == key.ChatId && turn.FileId == key.FileId);
            if (!isFileReferenced)
            {
                documentStorage.DeleteDocument(key);
            }
        }
        catch (Exception error)
        {
            logger.LogWarning(error, "Не удалось проверить сохранение DOCX {FileId}. Файл оставлен на диске", key.FileId);
        }
    }

    public async Task RemoveExpiredOrphansAsync(int batchSize, CancellationToken cancellationToken)
    {
        DateTime cutoff = DateTime.UtcNow - settings.AnswerTimeout - settings.LockGracePeriod;
        foreach (ChatFileKey[] batch in documentStorage.EnumerateDocumentsOlderThan(cutoff).Chunk(batchSize))
        {
            await DeleteOrphanedBatchAsync(batch, cancellationToken);
        }
    }

    private async Task DeleteOrphanedBatchAsync(ChatFileKey[] batch, CancellationToken cancellationToken)
    {
        Guid[] chats = batch.Select(file => file.ChatId).Distinct().ToArray();
        List<Guid> processing = await db.Chats.Where(chat => chats.Contains(chat.Id) && chat.ProcessingUntil > DateTime.UtcNow)
            .Select(chat => chat.Id).ToListAsync(cancellationToken);
        Guid[] fileIds = batch.Select(file => file.FileId).ToArray();
        var registered = await db.Turns.Where(turn => turn.FileId.HasValue && fileIds.Contains(turn.FileId.Value))
            .Select(turn => new { turn.ChatId, FileId = turn.FileId!.Value }).ToListAsync(cancellationToken);
        IEnumerable<ChatFileKey> saved = registered.Select(turn => new ChatFileKey(turn.ChatId, turn.FileId));
        foreach (ChatFileKey file in batch.Except(saved))
        {
            if (!processing.Contains(file.ChatId))
            {
                documentStorage.DeleteDocument(file);
            }
        }
    }
}