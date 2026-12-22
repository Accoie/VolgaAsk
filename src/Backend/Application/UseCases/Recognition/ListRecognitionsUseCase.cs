using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Application.Ports.Templates;

namespace VolgaAsk.Application.UseCases.Recognition;

public sealed class ListRecognitionsUseCase(
    IRecognitionReadRepository recognitionReadRepository,
    ITemplateFieldCatalog fieldCatalog)
{
    private const int CatalogBatchSize = 100;

    public async Task<(List<RecognitionSummary> Rows, int Total)> ExecuteAsync(Guid ownerId, RecognitionSearchCriteria criteria, CancellationToken cancellationToken)
    {
        if (!string.IsNullOrWhiteSpace(criteria.Search))
        {
            return await SearchByTemplateAndFieldsAsync(ownerId, criteria, cancellationToken);
        }

        List<RecognitionArchiveHeader> documents = await recognitionReadRepository.ListRecognitionHeadersAsync(ownerId, criteria, cancellationToken);
        TemplateVersion[] versions = documents.Select(document => document.Template).Distinct().ToArray();
        List<RecognitionTemplateSummary> archiveTemplates = await LoadArchiveTemplatesAsync(versions, cancellationToken);
        Dictionary<TemplateVersion, RecognitionTemplateSummary> templatesByVersion = archiveTemplates.ToDictionary(item => item.Version);
        Dictionary<Guid, string> applicantKeys = GetApplicantKeys(documents, templatesByVersion);
        Dictionary<Guid, string?> applicantNames = await recognitionReadRepository.ReadApplicantNamesAsync(ownerId, applicantKeys, cancellationToken);
        List<RecognitionSummary> rows = [];
        foreach (RecognitionArchiveHeader document in documents)
        {
            string title = templatesByVersion[document.Template].Title;
            rows.Add(new RecognitionSummary(document.Id, title, document.CreatedAt, applicantNames.GetValueOrDefault(document.Id)));
        }

        bool isLastPage = rows.Count < criteria.Limit && (criteria.Offset == 0 || rows.Count > 0);
        int total = isLastPage ? criteria.Offset + rows.Count : await recognitionReadRepository.CountRecognitionsAsync(ownerId, cancellationToken);
        return (rows, total);
    }

    private async Task<(List<RecognitionSummary> Rows, int Total)> SearchByTemplateAndFieldsAsync(
        Guid ownerId, RecognitionSearchCriteria criteria, CancellationToken cancellationToken)
    {
        TemplateVersion[] archiveVersions = await recognitionReadRepository.ListTemplateVersionsAsync(ownerId, cancellationToken);
        if (archiveVersions.Length == 0)
        {
            return ([], 0);
        }

        List<RecognitionTemplateSummary> templates = await LoadArchiveTemplatesAsync(archiveVersions, cancellationToken);
        return await recognitionReadRepository.SearchRecognitionsAsync(ownerId, criteria, templates, cancellationToken);
    }

    private static Dictionary<Guid, string> GetApplicantKeys(
        List<RecognitionArchiveHeader> documents, Dictionary<TemplateVersion, RecognitionTemplateSummary> templatesByVersion)
    {
        Dictionary<Guid, string> applicantKeys = [];
        foreach (RecognitionArchiveHeader document in documents)
        {
            if (templatesByVersion[document.Template].ApplicantKey is string key)
            {
                applicantKeys.Add(document.Id, key);
            }
        }

        return applicantKeys;
    }

    private async Task<List<RecognitionTemplateSummary>> LoadArchiveTemplatesAsync(TemplateVersion[] versions, CancellationToken cancellationToken)
    {
        List<RecognitionTemplateSummary> templates = [];
        foreach (TemplateVersion[] batch in versions.Chunk(CatalogBatchSize))
        {
            List<ArchivedTemplateField> fields = await fieldCatalog.GetArchivedTemplateFieldsAsync(batch, cancellationToken);
            ILookup<TemplateVersion, ArchivedTemplateField> groups = fields.ToLookup(field => new TemplateVersion(field.TemplateId, field.Revision));
            foreach (TemplateVersion version in batch)
            {
                IEnumerable<ArchivedTemplateField> definitions = groups[version];
                string title = definitions.FirstOrDefault()?.Title ?? version.TemplateId;
                string? key = definitions.FirstOrDefault(field => field.IsApplicantName)?.Key;
                templates.Add(new RecognitionTemplateSummary(version, title, key));
            }
        }

        return templates;
    }
}