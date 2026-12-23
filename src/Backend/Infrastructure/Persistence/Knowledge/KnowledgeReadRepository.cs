using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeReadRepository(KnowledgeDbContext db, KnowledgeDocumentSearch documentSearch) : IKnowledgeReadRepository
{
    public Task<string?> FindFileNameAsync(Guid id, CancellationToken cancellationToken)
    {
        return db.Documents
            .Where(row => row.Id == id && row.Status == KnowledgeDocument.Ready)
            .Select(row => row.Filename)
            .SingleOrDefaultAsync(cancellationToken);
    }

    public Task<bool> IsAvailableVersionAsync(Guid id, string? version, CancellationToken cancellationToken)
    {
        return db.Documents.Where(row => row.Status == KnowledgeDocument.Ready)
            .AnyAsync(row => row.Id == id && row.Checksum == version, cancellationToken);
    }

    public Task<List<AmendmentTarget>> ListAmendmentTargetsAsync(PaginationOptions window, CancellationToken cancellationToken)
    {
        return db.Documents.Where(row => row.Status == KnowledgeDocument.Ready)
            .OrderBy(row => row.Title).ThenBy(row => row.Id)
            .Skip(window.Offset).Take(window.Limit)
            .Select(row => new AmendmentTarget(row.Id, row.Title, row.Filename)).ToListAsync(cancellationToken);
    }

    public Task<KnowledgePage> GetKnowledgePageAsync(KnowledgeFilter filter, CancellationToken cancellationToken)
    {
        return documentSearch.SearchKnowledgePageAsync(filter, cancellationToken);
    }

    public Task<List<KnowledgeDocumentSummary>> ListKnowledgeDocumentsAsync(PaginationOptions window, CancellationToken cancellationToken)
    {
        return db.Documents.OrderByDescending(row => row.CreatedAt).ThenBy(row => row.Id)
            .Skip(window.Offset).Take(window.Limit)
            .Select(row => new KnowledgeDocumentSummary(
                row.Id,
                row.Title,
                row.Filename,
                row.DocumentDate,
                row.Status,
                row.ErrorCode,
                row.OcrApplied,
                row.EffectiveDate,
                db.Links.Where(link => link.DocumentId == row.Id)
                    .OrderBy(link => link.TargetDocumentId).Select(link => link.TargetDocumentId).ToArray()))
            .ToListAsync(cancellationToken);
    }

    public async Task<List<PortalDocument>> GetPortalCatalogAsync(PaginationOptions window, CancellationToken cancellationToken)
    {
        IQueryable<Guid> catalogEntryIds = db.QueryCatalogRepresentatives();
        return await db.QueryCatalog().Where(item => catalogEntryIds.Contains(item.Entry.Id))
            .OrderBy(item => item.Entry.Title).ThenBy(item => item.Entry.Id)
            .Skip(window.Offset).Take(window.Limit).SelectPortalDocuments().ToListAsync(cancellationToken);
    }

    public Task<PortalSync?> FindLastPortalSyncAsync(CancellationToken cancellationToken)
    {
        return db.Set<CatalogSync>()
            .Select(row => new PortalSync(row.Refreshed, row.Error))
            .FirstOrDefaultAsync(cancellationToken);
    }

    public Task<PortalDocument?> FindAvailableCatalogDocumentAsync(Guid catalogId, CancellationToken cancellationToken)
    {
        return db.QueryCatalog().Where(item => item.Entry.Id == catalogId).SelectPortalDocuments().SingleOrDefaultAsync(cancellationToken);
    }
}