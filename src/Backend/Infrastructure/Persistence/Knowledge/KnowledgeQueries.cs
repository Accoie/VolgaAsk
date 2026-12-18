using Microsoft.EntityFrameworkCore;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeQueries(KnowledgeDbContext db, KnowledgeBrowser browser) : IKnowledgeQueries
{
    public Task<string?> FindFilenameAsync(Guid id, CancellationToken cancellationToken)
    {
        return db.Documents
            .Where(row => row.Id == id && row.Status == KnowledgeDocument.Ready)
            .Select(row => row.Filename)
            .SingleOrDefaultAsync(cancellationToken);
    }

    public Task<bool> IsAvailableVersionAsync(Guid id, string? version, CancellationToken cancellationToken)
    {
        return db.Documents.AnyAsync(row => row.Id == id && row.Status == KnowledgeDocument.Ready && row.Checksum == version, cancellationToken);
    }

    public Task<List<AmendmentTarget>> GetTargetsAsync(ListWindow window, CancellationToken cancellationToken)
    {
        return db.Documents.Where(row => row.Status == KnowledgeDocument.Ready)
            .OrderBy(row => row.Title).ThenBy(row => row.Id)
            .Skip(window.Offset).Take(window.Limit)
            .Select(row => new AmendmentTarget(row.Id, row.Title, row.Filename)).ToListAsync(cancellationToken);
    }

    public Task<KnowledgePage> GetPageAsync(KnowledgeFilter filter, CancellationToken cancellationToken)
    {
        return browser.ReadAsync(filter, cancellationToken);
    }

    public Task<List<KbDocument>> GetDocumentsAsync(ListWindow window, CancellationToken cancellationToken)
    {
        return db.Documents.OrderByDescending(row => row.CreatedAt).ThenBy(row => row.Id)
            .Skip(window.Offset).Take(window.Limit)
            .Select(row => new KbDocument(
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

    public async Task<List<PortalDocument>> GetCatalogAsync(ListWindow window, CancellationToken cancellationToken)
    {
        IQueryable<Guid> ids = db.QueryCatalogRepresentatives();
        return await db.QueryCatalog().Where(item => ids.Contains(item.Entry.Id))
            .OrderBy(item => item.Entry.Title).ThenBy(item => item.Entry.Id)
            .Skip(window.Offset).Take(window.Limit).SelectPortalDocuments().ToListAsync(cancellationToken);
    }

    public Task<PortalSync?> FindLastSyncAsync(CancellationToken cancellationToken)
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