using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using Npgsql;

using VolgaAsk.Infrastructure.Persistence.Outbox;
using VolgaAsk.Infrastructure.Storage;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeRepository(KnowledgeDbContext db, PdfFileStorage files, ILogger<KnowledgeRepository> logger) : IKnowledgeRepository
{
    public async Task<int> DeleteAsync(Guid id, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        int changed = await db.Documents.Where(row => row.Id == id && row.Status != KnowledgeDocument.Deleting)
            .ExecuteUpdateAsync(
                update => update.SetProperty(row => row.Status, KnowledgeDocument.Deleting)
                    .SetProperty(row => row.Checksum, row => row.Status == KnowledgeDocument.Failed ? row.Id.ToString() : row.Checksum),
                cancellationToken);
        if (changed > 0)
        {
            await EnqueueAsync(id, IndexingOutboxMessage.DeleteDocument, cancellationToken);
            await transaction.CommitAsync(cancellationToken);
        }

        return changed;
    }

    public async Task<bool> RegisterAsync(PdfRegistration pdf, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        await PostgresTransactionLock.AcquireAsync(db, pdf.Id, cancellationToken);
        if (!File.Exists(files.GetOriginalPath(pdf.Id)))
        {
            throw new FileNotFoundException("Сохранённый PDF недоступен для регистрации.");
        }

        if (!await IsCatalogEntryAvailableAsync(pdf.Catalog, cancellationToken) || !await LinkTargetsAsync(pdf, cancellationToken))
        {
            return false;
        }

        return await InsertAsync(pdf, transaction, cancellationToken);
    }

    public async Task CleanupFailedRegistrationAsync(Guid id)
    {
        try
        {
            await RemoveUnregisteredFileAsync(id, CancellationToken.None);
        }
        catch (Exception error)
        {
            logger.LogWarning(error, "Проверка оставшегося PDF {DocumentId} отложена", id);
        }
    }

    internal async Task RemoveUnregisteredFilesAsync(Guid[] candidates, CancellationToken cancellationToken)
    {
        List<Guid> registered = await db.Documents.Where(row => candidates.Contains(row.Id))
            .Select(row => row.Id).ToListAsync(cancellationToken);
        foreach (Guid id in candidates.Except(registered))
        {
            // Повторная проверка под блокировкой защищает параллельную регистрацию.
            await RemoveUnregisteredFileAsync(id, cancellationToken);
        }
    }

    private async Task RemoveUnregisteredFileAsync(Guid id, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        await PostgresTransactionLock.AcquireAsync(db, id, cancellationToken);
        if (!await db.Documents.AnyAsync(row => row.Id == id, cancellationToken))
        {
            files.Delete(id);
        }

        await transaction.CommitAsync(cancellationToken);
    }

    private static KnowledgeDocument CreateKnowledgeDocument(PdfRegistration pdf)
    {
        return new KnowledgeDocument
        {
            Id = pdf.Id,
            Title = pdf.Title,
            Filename = pdf.Filename,
            Checksum = pdf.Checksum,
            Source = pdf.Catalog?.Url,
            Status = KnowledgeDocument.Queued,
            CreatedAt = DateTime.UtcNow,
            DocumentDate = pdf.Date,
            EffectiveDate = pdf.EffectiveDate,
            CatalogId = pdf.Catalog?.Id,
        };
    }

    private async Task<bool> InsertAsync(PdfRegistration pdf, IDbContextTransaction transaction, CancellationToken cancellationToken)
    {
        db.Documents.Add(CreateKnowledgeDocument(pdf));
        try
        {
            await EnqueueAsync(pdf.Id, IndexingOutboxMessage.IndexDocument, cancellationToken);
            await transaction.CommitAsync(cancellationToken);
            return true;
        }
        catch (DbUpdateException error) when (error.InnerException is PostgresException { SqlState: PostgresErrorCodes.UniqueViolation })
        {
            return false;
        }
    }

    private async Task<bool> IsCatalogEntryAvailableAsync(PortalDocument? catalog, CancellationToken cancellationToken)
    {
        if (catalog == null)
        {
            return true;
        }

        return await db.Catalog.AnyAsync(row => row.Id == catalog.Id && row.Available && row.Url == catalog.Url, cancellationToken);
    }

    private async Task<bool> LinkTargetsAsync(PdfRegistration pdf, CancellationToken cancellationToken)
    {
        Guid[] ids = pdf.TargetIds?.Distinct().ToArray() ?? [];
        if (ids.Length == 0)
        {
            return true;
        }

        // Блокировка до фиксации связи исключает удаление документа между проверкой и вставкой.
        int locked = await db.Documents.Where(row => ids.Contains(row.Id) && row.Status == KnowledgeDocument.Ready)
            .ExecuteUpdateAsync(update => update.SetProperty(row => row.Status, row => row.Status), cancellationToken);
        if (locked != ids.Length)
        {
            return false;
        }

        db.Links.AddRange(ids.Select(id => new DocumentLink { DocumentId = pdf.Id, TargetDocumentId = id }));
        return true;
    }

    private Task EnqueueAsync(Guid id, string type, CancellationToken cancellationToken)
    {
        db.Outbox.Add(new IndexingOutboxMessage { MessageType = type, DocumentId = id });
        return db.SaveChangesAsync(cancellationToken);
    }
}