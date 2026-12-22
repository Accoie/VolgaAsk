namespace VolgaAsk;

public sealed class RecognitionArchive(IRecognitionRepository store, IFieldCatalog catalog)
{
    private const int CatalogBatchSize = 100;

    public async Task<(List<RecognitionSummary> Rows, int Total)> ListAsync(Guid owner, ArchivePage page, CancellationToken cancellationToken)
    {
        if (!string.IsNullOrWhiteSpace(page.Search))
        {
            TemplateVersion[] archiveVersions = await store.ListVersionsAsync(owner, cancellationToken);
            if (archiveVersions.Length == 0)
            {
                return ([], 0);
            }

            List<ArchiveTemplate> templates = await LoadTemplatesAsync(archiveVersions, cancellationToken);
            return await store.SearchAsync(owner, page, templates, cancellationToken);
        }

        List<ArchiveHeader> documents = await store.ListAsync(owner, page, cancellationToken);
        TemplateVersion[] versions = documents.Select(document => document.Template).Distinct().ToArray();
        List<ArchiveTemplate> metadata = await LoadTemplatesAsync(versions, cancellationToken);
        Dictionary<TemplateVersion, ArchiveTemplate> byVersion = metadata.ToDictionary(item => item.Version);
        Dictionary<Guid, string> keys = [];
        foreach (ArchiveHeader document in documents)
        {
            if (byVersion[document.Template].ApplicantKey is string key)
            {
                keys.Add(document.Id, key);
            }
        }

        Dictionary<Guid, string?> applicants = await store.ReadApplicantsAsync(owner, keys, cancellationToken);
        List<RecognitionSummary> rows = [];
        foreach (ArchiveHeader document in documents)
        {
            string title = byVersion[document.Template].Title;
            rows.Add(new RecognitionSummary(document.Id, title, document.CreatedAt, applicants.GetValueOrDefault(document.Id)));
        }

        bool lastPage = rows.Count < page.Limit && (page.Offset == 0 || rows.Count > 0);
        int total = lastPage ? page.Offset + rows.Count : await store.CountAsync(owner, cancellationToken);
        return (rows, total);
    }

    public async Task<RecognitionDetails?> FindAsync(Guid owner, Guid id, CancellationToken cancellationToken)
    {
        ArchiveEntry? document = await store.FindAsync(owner, id, cancellationToken);
        if (document is null)
        {
            return null;
        }

        List<ArchivedField> fields = await catalog.GetFieldsAsync([document.Template], cancellationToken);
        return RecognitionView.BuildDetails(document, fields);
    }

    public Task<OriginalFile?> FindSourceAsync(Guid owner, Guid id, CancellationToken cancellationToken)
    {
        return store.FindSourceAsync(owner, id, cancellationToken);
    }

    public Task<bool> DeleteAsync(Guid owner, Guid id, CancellationToken cancellationToken)
    {
        return store.DeleteAsync(owner, id, cancellationToken);
    }

    public Task ClearAsync(Guid owner, CancellationToken cancellationToken)
    {
        return store.ClearAsync(owner, cancellationToken);
    }

    private async Task<List<ArchiveTemplate>> LoadTemplatesAsync(TemplateVersion[] versions, CancellationToken cancellationToken)
    {
        List<ArchiveTemplate> templates = [];
        foreach (TemplateVersion[] batch in versions.Chunk(CatalogBatchSize))
        {
            List<ArchivedField> fields = await catalog.GetFieldsAsync(batch, cancellationToken);
            ILookup<TemplateVersion, ArchivedField> groups = fields.ToLookup(field => new TemplateVersion(field.TemplateId, field.Revision));
            foreach (TemplateVersion version in batch)
            {
                IEnumerable<ArchivedField> definitions = groups[version];
                string title = definitions.FirstOrDefault()?.Title ?? version.TemplateId;
                string? key = definitions.FirstOrDefault(field => field.IsApplicantName)?.Key;
                templates.Add(new ArchiveTemplate(version, title, key));
            }
        }

        return templates;
    }
}