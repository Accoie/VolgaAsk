namespace VolgaAsk;

public sealed class RecognitionArchive(IRecognitionRepository store, IFieldCatalog catalog)
{
    private const string ApplicantName = "full_name";

    public async Task<(List<RecognitionSummary> Rows, int Total)> ListAsync(Guid owner, ArchivePage page, CancellationToken cancellationToken)
    {
        List<ArchiveHeader> documents = await store.ListAsync(owner, page, cancellationToken);
        TemplateVersion[] versions = documents.Select(document => document.Template).Distinct().ToArray();
        ILookup<TemplateVersion, ArchivedField> fields = await GetFieldDefinitionsAsync(versions, cancellationToken);
        Dictionary<Guid, string> keys = GetApplicantKeys(documents, fields);
        Dictionary<Guid, string?> applicants = await store.ReadApplicantsAsync(owner, keys, cancellationToken);
        List<RecognitionSummary> rows = [];
        foreach (ArchiveHeader document in documents)
        {
            string title = fields[document.Template].FirstOrDefault()?.Title ?? document.Template.TemplateId;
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

    private static Dictionary<Guid, string> GetApplicantKeys(List<ArchiveHeader> documents, ILookup<TemplateVersion, ArchivedField> fields)
    {
        Dictionary<Guid, string> keys = [];
        foreach (ArchiveHeader document in documents)
        {
            ArchivedField? applicant = fields[document.Template].FirstOrDefault(field => field.ProfileKey == ApplicantName);
            if (applicant != null)
            {
                keys.Add(document.Id, applicant.Key);
            }
        }

        return keys;
    }

    private async Task<ILookup<TemplateVersion, ArchivedField>> GetFieldDefinitionsAsync(TemplateVersion[] versions, CancellationToken cancellationToken)
    {
        List<ArchivedField> fields = [];
        if (versions.Length > 0)
        {
            fields = await catalog.GetFieldsAsync(versions, cancellationToken);
        }

        return fields.ToLookup(field => new TemplateVersion(field.TemplateId, field.Revision));
    }
}