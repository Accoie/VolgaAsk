using System.Text.Json;

using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.ValueObjects;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Persistence.Recognition;

public sealed class RecognitionReadRepository(ApplicationDbContext db) : IRecognitionReadRepository
{
    public Task<TemplateVersion[]> ListTemplateVersionsAsync(Guid ownerId, CancellationToken cancellationToken)
    {
        return db.QueryOwnedRecognitions(ownerId)
            .Select(row => new TemplateVersion(row.TemplateId, row.Revision))
            .Distinct()
            .ToArrayAsync(cancellationToken);
    }

    public async Task<(List<RecognitionSummary> Rows, int Total)> SearchRecognitionsAsync(
        Guid ownerId, RecognitionSearchCriteria criteria, List<RecognitionTemplateSummary> templates, CancellationToken cancellationToken)
    {
        // Каталог хранится в другом сервисе. В запрос передаются только названия и ключи полей по версиям.
        using JsonDocument titles = JsonSerializer.SerializeToDocument(templates.ToDictionary(GetTemplateVersionKey, template => template.Title));
        using JsonDocument applicantKeysByDocument = JsonSerializer.SerializeToDocument(templates.ToDictionary(GetTemplateVersionKey, template => template.ApplicantKey));
        string pattern = SearchPatternBuilder.BuildContainsPattern(criteria.Search!);
        var matches = db.QueryOwnedRecognitions(ownerId)
            .Select(row => new
            {
                row.Id,
                row.CreatedAt,
                Title = ExtractTemplateMetadata(titles, row.TemplateId + "/" + row.Revision.ToString()) ?? row.TemplateId,
                Applicant = ExtractFieldValue(row.Values, ExtractTemplateMetadata(applicantKeysByDocument, row.TemplateId + "/" + row.Revision.ToString())),
                LocalDate = FormatRecognitionDate(row.CreatedAt.AddMinutes(criteria.UtcOffsetMinutes).UtcDateTime, "DD.MM.YYYY"),
            })
            .Where(row => EF.Functions.ILike(row.Title, pattern, SearchPatternBuilder.Escape) ||
                EF.Functions.ILike(row.Applicant!, pattern, SearchPatternBuilder.Escape) ||
                EF.Functions.ILike(row.LocalDate, pattern, SearchPatternBuilder.Escape));
        List<RecognitionSummary> rows = await matches.OrderByDescending(row => row.CreatedAt)
            .ThenByDescending(row => row.Id)
            .Skip(criteria.Offset)
            .Take(criteria.Limit)
            .Select(row => new RecognitionSummary(row.Id, row.Title, row.CreatedAt, row.Applicant))
            .ToListAsync(cancellationToken);
        bool isLastPage = rows.Count < criteria.Limit && (criteria.Offset == 0 || rows.Count > 0);
        int total = isLastPage ? criteria.Offset + rows.Count : await matches.CountAsync(cancellationToken);
        return (rows, total);
    }

    public Task<int> CountRecognitionsAsync(Guid ownerId, CancellationToken cancellationToken)
    {
        return db.QueryOwnedRecognitions(ownerId).CountAsync(cancellationToken);
    }

    public Task<List<RecognitionArchiveHeader>> ListRecognitionHeadersAsync(Guid ownerId, RecognitionSearchCriteria criteria, CancellationToken cancellationToken)
    {
        return db.QueryOwnedRecognitions(ownerId)
            .OrderByDescending(row => row.CreatedAt)
            .ThenByDescending(row => row.Id)
            .Skip(criteria.Offset)
            .Take(criteria.Limit)
            .Select(row => new RecognitionArchiveHeader(row.Id, new TemplateVersion(row.TemplateId, row.Revision), row.CreatedAt))
            .ToListAsync(cancellationToken);
    }

    public Task<Dictionary<Guid, string?>> ReadApplicantNamesAsync(Guid ownerId, Dictionary<Guid, string> applicantKeysByDocument, CancellationToken cancellationToken)
    {
        IQueryable<RecognizedDocument> documents = db.QueryOwnedRecognitions(ownerId);
        IQueryable<ApplicantNameRow>? applicants = null;
        foreach (IGrouping<string, KeyValuePair<Guid, string>> group in applicantKeysByDocument.GroupBy(pair => pair.Value))
        {
            Guid[] documentIds = group.Select(pair => pair.Key).ToArray();
            string field = group.Key;
            IQueryable<ApplicantNameRow> names = documents.Where(row => documentIds.Contains(row.Id))
                .Select(row => new ApplicantNameRow { Id = row.Id, Name = ExtractFieldValue(row.Values, field) });
            applicants = applicants == null ? names : applicants.Concat(names);
        }

        if (applicants == null)
        {
            return Task.FromResult(new Dictionary<Guid, string?>());
        }

        return applicants.ToDictionaryAsync(row => row.Id, row => row.Name, cancellationToken);
    }

    public async Task<RecognitionArchiveEntry?> FindArchiveEntryAsync(Guid ownerId, Guid id, CancellationToken cancellationToken)
    {
        var record = await db.QueryOwnedRecognitions(ownerId).Where(row => row.Id == id)
            .Select(row => new
            {
                Document = row,
                Source = row.Source == null ? null : new SourceDetails(row.Source.Filename, row.Source.ContentType, row.Source.Transcript),
            })
            .SingleOrDefaultAsync(cancellationToken);
        if (record is null)
        {
            return null;
        }

        return MapArchiveEntry(record.Document) with { Source = record.Source };
    }

    public Task<OriginalFile?> FindOriginalFileAsync(Guid ownerId, Guid id, CancellationToken cancellationToken)
    {
        return db.QueryOwnedRecognitions(ownerId).Where(row => row.Id == id).Select(row => row.Source).SingleOrDefaultAsync(cancellationToken);
    }

    internal static void ConfigureSearchFunctions(ModelBuilder model)
    {
        model.HasDbFunction(() => ExtractFieldValue("", "")).HasName("jsonb_extract_path_text").IsBuiltIn()
            .HasParameter("values").HasStoreType("jsonb");
        model.HasDbFunction(() => ExtractTemplateMetadata(null!, "")).HasName("jsonb_extract_path_text").IsBuiltIn();
        model.HasDbFunction(() => FormatRecognitionDate(default, "")).HasName("to_char").IsBuiltIn()
            .HasParameter("date").HasStoreType("timestamp without time zone");
    }

    private static RecognitionArchiveEntry MapArchiveEntry(RecognizedDocument document)
    {
        TemplateVersion version = new(document.TemplateId, document.Revision);
        Dictionary<string, FieldValue> values = JsonSerializer.Deserialize<Dictionary<string, FieldValue>>(document.Values, CoreServiceJson.Options)
            ?? throw new JsonException("В документе отсутствует набор полей.");
        return new RecognitionArchiveEntry(document.Id, version, document.CreatedAt, values);
    }

    private static string GetTemplateVersionKey(RecognitionTemplateSummary template)
    {
        return FormattableString.Invariant($"{template.Version.TemplateId}/{template.Version.Revision}");
    }

    private static string FormatRecognitionDate(DateTime date, string format)
    {
        throw new NotSupportedException("Форматирование даты выполняется в PostgreSQL.");
    }

    private static string? ExtractTemplateMetadata(JsonDocument metadata, string version)
    {
        throw new NotSupportedException("Поиск по версии шаблона выполняется в PostgreSQL.");
    }

    private static string? ExtractFieldValue(string values, string? key)
    {
        throw new NotSupportedException("Извлечение поля выполняется в PostgreSQL.");
    }

    private sealed class ApplicantNameRow
    {
        public Guid Id { get; init; }

        public string? Name { get; init; }
    }
}