using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class OrphanedPdfCleanup(
    KnowledgeDbContext db,
    IPdfFileStorage pdfStorage,
    ILogger<OrphanedPdfCleanup> logger) : IOrphanedPdfCleanup
{
    public async Task RemoveExpiredOrphansAsync(DateTime cutoff, int batchSize, CancellationToken cancellationToken)
    {
        foreach (Guid[] documentIds in pdfStorage.EnumerateOriginalsOlderThan(cutoff).Chunk(batchSize))
        {
            await RemoveUnregisteredFilesAsync(documentIds, cancellationToken);
        }
    }

    public async Task RemovePdfIfUnregisteredAsync(Guid documentId)
    {
        try
        {
            await RemoveUnregisteredFileAsync(documentId, CancellationToken.None);
        }
        catch (Exception error)
        {
            logger.LogWarning(error, "Проверка оставшегося PDF {DocumentId} отложена", documentId);
        }
    }

    private async Task RemoveUnregisteredFilesAsync(Guid[] candidates, CancellationToken cancellationToken)
    {
        List<Guid> registered = await db.Documents.Where(row => candidates.Contains(row.Id))
            .Select(row => row.Id).ToListAsync(cancellationToken);
        foreach (Guid documentId in candidates.Except(registered))
        {
            // Повторная проверка под блокировкой защищает параллельную регистрацию.
            await RemoveUnregisteredFileAsync(documentId, cancellationToken);
        }
    }

    private async Task RemoveUnregisteredFileAsync(Guid documentId, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        await PostgresTransactionLock.AcquireTransactionLockAsync(db, documentId, cancellationToken);
        if (!await db.Documents.AnyAsync(row => row.Id == documentId, cancellationToken))
        {
            pdfStorage.DeletePdf(documentId);
        }

        await transaction.CommitAsync(cancellationToken);
    }
}