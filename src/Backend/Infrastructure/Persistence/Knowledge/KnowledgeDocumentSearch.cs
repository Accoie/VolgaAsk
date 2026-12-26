using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Knowledge;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeDocumentSearch(KnowledgeDbContext db)
{
    internal async Task<KnowledgePage> SearchKnowledgePageAsync(KnowledgeFilter filter, CancellationToken cancellationToken)
    {
        IQueryable<KnowledgeItem> matches = QueryMatchingDocuments(filter.Search);
        var counts = await matches.GroupBy(row => row.FromPortal)
            .Select(group => new
            {
                Portal = group.Key,
                Count = group.Count(),
                Pending = group.Any(row => row.Status != KnowledgeDocument.Ready && row.Status != KnowledgeDocument.Failed),
            })
            .ToDictionaryAsync(row => row.Portal, cancellationToken);

        if (filter.Section != KnowledgeSection.All)
        {
            bool isPortalSection = filter.Section == KnowledgeSection.Portal;
            matches = matches.Where(item => item.FromPortal == isPortalSection);
        }

        List<KnowledgeItem> items = await matches.OrderBy(item => item.Title).ThenBy(item => item.Filename)
            .ThenBy(item => item.Id).ThenBy(item => item.FromPortal)
            .Skip(filter.Offset).Take(filter.Limit).ToListAsync(cancellationToken);
        await LoadTargetTitlesAsync(items, cancellationToken);
        var library = counts.GetValueOrDefault(false);
        int portalCount = counts.GetValueOrDefault(true)?.Count ?? 0;
        return new KnowledgePage(items, library?.Count ?? 0, portalCount, null, library?.Pending ?? false);
    }

    private IQueryable<KnowledgeItem> QueryMatchingDocuments(string? search)
    {
        IQueryable<KnowledgeItem> items = QueryLibrary().Concat(QueryPortal());
        if (string.IsNullOrWhiteSpace(search))
        {
            return items;
        }

        string pattern = SearchPatternBuilder.BuildContainsPattern(search);
        return items.Where(item => EF.Functions.ILike(item.Title + " " + item.Filename, pattern, SearchPatternBuilder.Escape));
    }

    private IQueryable<KnowledgeItem> QueryLibrary()
    {
        return db.Documents.Select(row => new KnowledgeItem
        {
            Id = row.Id,
            Title = row.Title,
            Filename = row.Filename,
            FromPortal = false,
            CanImport = false,
            OtherCopy = false,
            CatalogDocumentId = row.CatalogDocumentId,
            UpdateChecksum = db.Catalog
                .Where(entry => entry.Id == row.CatalogDocumentId && entry.Available && row.Status == KnowledgeDocument.Ready)
                .Where(entry => entry.Checksum != row.Checksum && !db.Updates.Any(update => update.PreviousId == row.Id))
                .Select(entry => entry.Checksum).FirstOrDefault(),
            Date = row.DocumentDate,
            EffectiveDate = row.EffectiveDate,
            Status = row.Status,
            ErrorCode = row.ErrorCode,
        });
    }

    private IQueryable<KnowledgeItem> QueryPortal()
    {
        return db.QueryCatalog().Where(item => !item.InLibrary)
            .Select(item => new KnowledgeItem
            {
                Id = item.Entry.Id,
                Title = item.Entry.Title,
                Filename = item.Entry.Filename,
                FromPortal = true,
                CanImport = true,
                OtherCopy = item.OtherCopy,
                CatalogDocumentId = null,
                UpdateChecksum = null,
                Date = null,
                EffectiveDate = null,
                Status = null,
                ErrorCode = null,
            });
    }

    private async Task LoadTargetTitlesAsync(List<KnowledgeItem> items, CancellationToken cancellationToken)
    {
        Guid[] libraryDocumentIds = items.Where(item => !item.FromPortal).Select(item => item.Id).ToArray();
        if (libraryDocumentIds.Length == 0)
        {
            return;
        }

        var targets = await (from link in db.Links
                             join target in db.Documents on link.TargetDocumentId equals target.Id
                             where libraryDocumentIds.Contains(link.DocumentId)
                             orderby target.Title
                             select new { link.DocumentId, target.Title }).ToListAsync(cancellationToken);
        ILookup<Guid, string> titles = targets.ToLookup(row => row.DocumentId, row => row.Title);
        for (int index = 0; index < items.Count; index++)
        {
            KnowledgeItem item = items[index];
            if (!item.FromPortal && titles.Contains(item.Id))
            {
                items[index] = item with { TargetTitles = titles[item.Id].ToArray() };
            }
        }
    }
}