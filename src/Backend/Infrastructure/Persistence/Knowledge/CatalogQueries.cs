using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

internal static class CatalogQueries
{
    internal static IQueryable<Guid> QueryCatalogRepresentatives(this KnowledgeDbContext db)
    {
        return db.QueryCatalog().GroupBy(item => item.Entry.Checksum ?? item.Entry.Id.ToString())
            .Select(group => group.OrderByDescending(item => item.OtherCopy)
                .ThenBy(item => item.Entry.Id).Select(item => item.Entry.Id).First());
    }

    internal static IQueryable<CatalogMatch> QueryCatalog(this KnowledgeDbContext db)
    {
        return db.Catalog.Where(entry => entry.Available).Select(entry => new CatalogMatch
        {
            Entry = entry,
            InLibrary = db.Documents.Any(row => row.Checksum == entry.Checksum && row.Status != KnowledgeDocument.Failed),
            OtherCopy = db.Documents.Where(row => row.Status == KnowledgeDocument.Ready)
                .Any(row => row.CatalogId == entry.Id && row.Checksum != entry.Checksum),
        });
    }

    internal static IQueryable<PortalDocument> SelectPortalDocuments(this IQueryable<CatalogMatch> matches)
    {
        return matches.Select(item => new PortalDocument(
            item.Entry.Id,
            item.Entry.Url,
            item.Entry.Title,
            item.Entry.Filename,
            item.Entry.Checksum,
            item.InLibrary,
            item.OtherCopy));
    }
}