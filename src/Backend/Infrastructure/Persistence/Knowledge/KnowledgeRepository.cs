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

        if (!await IsCatalogEntryAvailableAsync(pdf.Catalog, cancellationToken) || !await TryLinkAmendmentTargetsAsync(pdf, cancellationToken))
        {
            return false;
        }

        return await TryInsertAndEnqueueIndexingAsync(pdf, transaction, cancellationToken);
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
            CatalogId = pdf.Catalog?.Id,
        };
    }

    private async Task<bool> TryInsertAndEnqueueIndexingAsync(
        KnowledgeDocumentRegistration pdf,
        IDbContextTransaction transaction,
        CancellationToken cancellationToken)
    {
        db.Documents.Add(CreateKnowledgeDocument(pdf));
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

    private async Task<bool> IsCatalogEntryAvailableAsync(PortalDocument? catalog, CancellationToken cancellationToken)
    {
        if (catalog == null)
        {
            return true;
        }

        return await db.Catalog.Where(row => row.Available)
            .AnyAsync(row => row.Id == catalog.Id && row.Checksum == catalog.Checksum, cancellationToken);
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