using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using Npgsql;

using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Knowledge;
using VolgaAsk.Infrastructure.Persistence.Outbox;
using VolgaAsk.Infrastructure.Storage;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeRepository(KnowledgeDbContext db, IPdfFileStorage pdfStorage) : IKnowledgeRepository
{
    public async Task<int> EnqueueDeletionAsync(Guid documentId, CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        await PostgresTransactionLock.AcquireTransactionLockAsync(db, documentId, cancellationToken);
        if (await db.Updates.AnyAsync(update => update.PreviousId == documentId, cancellationToken))
        {
            return 0;
        }

        int markedDocumentCount = await db.Documents.Where(row => row.Id == documentId && row.Status != KnowledgeDocument.Deleting)
            .ExecuteUpdateAsync(
                update => update.SetProperty(row => row.Status, KnowledgeDocument.Deleting)
                    .SetProperty(row => row.Checksum, row => row.Status == KnowledgeDocument.Failed ? row.Id.ToString() : row.Checksum),
                cancellationToken);
        if (markedDocumentCount > 0)
        {
            await SaveWithOutboxMessageAsync(documentId, IndexingOutboxMessage.DeleteDocument, cancellationToken);
            await transaction.CommitAsync(cancellationToken);
        }

        return markedDocumentCount;
    }

    public async Task<bool> TryRegisterAndEnqueueIndexingAsync(
        KnowledgeDocumentRegistration pdf,
        CancellationToken cancellationToken)
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        await PostgresTransactionLock.AcquireTransactionLockAsync(db, pdf.Id, cancellationToken);
        if (pdfStorage.FindFilePath(pdf.Id) is null)
        {
            throw new FileNotFoundException("Сохранённый PDF недоступен для регистрации.");
        }

        if (!await IsCatalogDocumentAvailableAsync(pdf, cancellationToken))
        {
            return false;
        }

        KnowledgeDocument document = CreateKnowledgeDocument(pdf);
        if (pdf.ReplacesId is Guid previousId)
        {
            if (!await PrepareUpdateAsync(document, previousId, cancellationToken))
            {
                return false;
            }
        }
        else if (!await TryLinkAmendmentTargetsAsync(pdf, cancellationToken))
        {
            return false;
        }

        return await TryInsertAndEnqueueIndexingAsync(document, transaction, cancellationToken);
    }

    private static KnowledgeDocument CreateKnowledgeDocument(KnowledgeDocumentRegistration pdf)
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
            CatalogDocumentId = pdf.Catalog?.Id,
        };
    }

    private async Task<bool> TryInsertAndEnqueueIndexingAsync(
        KnowledgeDocument pdf,
        IDbContextTransaction transaction,
        CancellationToken cancellationToken)
    {
        db.Documents.Add(pdf);
        try
        {
            await SaveWithOutboxMessageAsync(pdf.Id, IndexingOutboxMessage.IndexDocument, cancellationToken);
            await transaction.CommitAsync(cancellationToken);
            return true;
        }
        catch (DbUpdateException error) when (error.InnerException is PostgresException { SqlState: PostgresErrorCodes.UniqueViolation })
        {
            return false;
        }
    }

    private async Task<bool> IsCatalogDocumentAvailableAsync(KnowledgeDocumentRegistration pdf, CancellationToken cancellationToken)
    {
        PortalDocument? catalog = pdf.Catalog;
        if (catalog == null)
        {
            return true;
        }

        await PostgresTransactionLock.AcquireTransactionLockAsync(db, catalog.Id, cancellationToken);
        if (pdf.ReplacesId is null)
        {
            bool imported = await db.Documents.AnyAsync(
                row => row.CatalogDocumentId == catalog.Id && row.Status != KnowledgeDocument.Failed, cancellationToken);
            if (imported)
            {
                return false;
            }
        }

        return await db.Catalog.Where(row => row.Available)
            .AnyAsync(row => row.Id == catalog.Id && row.Checksum == catalog.Checksum, cancellationToken);
    }

    private async Task<bool> PrepareUpdateAsync(KnowledgeDocument document, Guid previousId, CancellationToken cancellationToken)
    {
        await PostgresTransactionLock.AcquireTransactionLockAsync(db, previousId, cancellationToken);
        KnowledgeDocument? previous = await db.Documents.AsNoTracking()
            .Where(row => row.Id == previousId && row.CatalogDocumentId == document.CatalogDocumentId)
            .Where(row => row.Status == KnowledgeDocument.Ready && row.Checksum != document.Checksum)
            .SingleOrDefaultAsync(cancellationToken);
        if (previous is null)
        {
            return false;
        }

        document.Title = previous.Title;
        document.DocumentDate = previous.DocumentDate;
        document.EffectiveDate = previous.EffectiveDate;
        db.Updates.Add(new DocumentUpdate { DocumentId = document.Id, PreviousId = previousId });
        return true;
    }

    private async Task<bool> TryLinkAmendmentTargetsAsync(
        KnowledgeDocumentRegistration pdf,
        CancellationToken cancellationToken)
    {
        Guid[] targetIds = pdf.TargetIds?.Distinct().ToArray() ?? [];
        if (targetIds.Length == 0)
        {
            return true;
        }

        // Блокировка до фиксации связи исключает удаление документа между проверкой и вставкой.
        int lockedTargetCount = await db.Documents.Where(row => targetIds.Contains(row.Id) && row.Status == KnowledgeDocument.Ready)
            .ExecuteUpdateAsync(update => update.SetProperty(row => row.Status, row => row.Status), cancellationToken);
        if (lockedTargetCount != targetIds.Length)
        {
            return false;
        }

        db.Links.AddRange(targetIds.Select(targetId => new DocumentLink { DocumentId = pdf.Id, TargetDocumentId = targetId }));
        return true;
    }

    private Task SaveWithOutboxMessageAsync(Guid documentId, string type, CancellationToken cancellationToken)
    {
        db.Outbox.Add(new IndexingOutboxMessage { MessageType = type, DocumentId = documentId });
        return db.SaveChangesAsync(cancellationToken);
    }
}