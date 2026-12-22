using Microsoft.EntityFrameworkCore;

using VolgaAsk.Infrastructure.Storage;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class OrphanedDocumentCleanup(ApplicationDbContext db, GeneratedDocumentStorage files, ChatSettings settings)
{
    internal async Task RunAsync(int batchSize, CancellationToken cancellationToken)
    {
        DateTime cutoff = DateTime.UtcNow - settings.AnswerTimeout - settings.LockGracePeriod;
        foreach ((Guid ChatId, Guid FileId)[] batch in files.EnumerateDocuments(cutoff).Chunk(batchSize))
        {
            await RemoveUnregisteredAsync(batch, cancellationToken);
        }
    }

    private async Task RemoveUnregisteredAsync((Guid ChatId, Guid FileId)[] batch, CancellationToken cancellationToken)
    {
        Guid[] chats = batch.Select(file => file.ChatId).Distinct().ToArray();
        List<Guid> processing = await db.Chats.Where(chat => chats.Contains(chat.Id) && chat.ProcessingUntil > DateTime.UtcNow)
            .Select(chat => chat.Id).ToListAsync(cancellationToken);
        Guid[] ids = batch.Select(file => file.FileId).ToArray();
        var registered = await db.Turns.Where(turn => turn.FileId.HasValue && ids.Contains(turn.FileId.Value))
            .Select(turn => new { turn.ChatId, FileId = turn.FileId!.Value }).ToListAsync(cancellationToken);
        IEnumerable<(Guid ChatId, Guid FileId)> saved = registered.Select(turn => (turn.ChatId, turn.FileId));
        foreach ((Guid ChatId, Guid FileId) file in batch.Except(saved))
        {
            if (!processing.Contains(file.ChatId))
            {
                files.Delete(file.ChatId, file.FileId);
            }
        }
    }
}