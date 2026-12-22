using System.Text.Json;

using Microsoft.EntityFrameworkCore;

using Npgsql;

using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Persistence.Recognition;

/// <summary>Сохранение распознанных заявлений с проверкой повторных запросов.</summary>
public sealed class RecognitionRepository(ApplicationDbContext db) : IRecognitionRepository
{
    public Task<TemplateVersion[]> ListVersionsAsync(Guid owner, CancellationToken cancellationToken)
    {
        return QueryOwnedDocuments(owner)
            .Select(row => new TemplateVersion(row.TemplateId, row.Revision))
            .Distinct()
            .ToArrayAsync(cancellationToken);
    }

    public async Task<(List<RecognitionSummary> Rows, int Total)> SearchAsync(
        Guid owner, ArchivePage page, List<ArchiveTemplate> templates, CancellationToken cancellationToken)
    {
        // Каталог хранится в другом сервисе. В запрос передаются только названия и ключи полей по версиям.
        using JsonDocument titles = JsonSerializer.SerializeToDocument(templates.ToDictionary(VersionKey, template => template.Title));
        using JsonDocument keys = JsonSerializer.SerializeToDocument(templates.ToDictionary(VersionKey, template => template.ApplicantKey));
        string pattern = SearchPattern.Contains(page.Search!);
        var matches = QueryOwnedDocuments(owner)
            .Select(row => new
            {
                row.Id,
                row.CreatedAt,
                Title = ExtractMetadata(titles, row.TemplateId + "/" + row.Revision.ToString()) ?? row.TemplateId,
                Applicant = ExtractField(row.Values, ExtractMetadata(keys, row.TemplateId + "/" + row.Revision.ToString())),
                LocalDate = FormatDate(row.CreatedAt.AddMinutes(page.UtcOffsetMinutes).UtcDateTime, "DD.MM.YYYY"),
            })
            .Where(row => EF.Functions.ILike(row.Title, pattern, SearchPattern.Escape) ||
                EF.Functions.ILike(row.Applicant!, pattern, SearchPattern.Escape) ||
                EF.Functions.ILike(row.LocalDate, pattern, SearchPattern.Escape));
        List<RecognitionSummary> rows = await matches.OrderByDescending(row => row.CreatedAt)
            .ThenByDescending(row => row.Id)
            .Skip(page.Offset)
            .Take(page.Limit)
            .Select(row => new RecognitionSummary(row.Id, row.Title, row.CreatedAt, row.Applicant))
            .ToListAsync(cancellationToken);
        bool lastPage = rows.Count < page.Limit && (page.Offset == 0 || rows.Count > 0);
        int total = lastPage ? page.Offset + rows.Count : await matches.CountAsync(cancellationToken);
        return (rows, total);
    }

    public Task<int> CountAsync(Guid owner, CancellationToken cancellationToken)
    {
        return QueryOwnedDocuments(owner).CountAsync(cancellationToken);
    }

    public Task<List<ArchiveHeader>> ListAsync(Guid owner, ArchivePage page, CancellationToken cancellationToken)
    {
        return QueryOwnedDocuments(owner)
            .OrderByDescending(row => row.CreatedAt)
            .ThenByDescending(row => row.Id)
            .Skip(page.Offset)
            .Take(page.Limit)
            .Select(row => new ArchiveHeader(row.Id, new TemplateVersion(row.TemplateId, row.Revision), row.CreatedAt))
            .ToListAsync(cancellationToken);
    }

    public Task<Dictionary<Guid, string?>> ReadApplicantsAsync(Guid owner, Dictionary<Guid, string> keys, CancellationToken cancellationToken)
    {
        IQueryable<RecognizedDocument> documents = QueryOwnedDocuments(owner);
        IQueryable<Applicant>? applicants = null;
        foreach (IGrouping<string, KeyValuePair<Guid, string>> group in keys.GroupBy(pair => pair.Value))
        {
            Guid[] ids = group.Select(pair => pair.Key).ToArray();
            string field = group.Key;
            IQueryable<Applicant> names = documents.Where(row => ids.Contains(row.Id))
                .Select(row => new Applicant { Id = row.Id, Name = ExtractField(row.Values, field) });
            applicants = applicants == null ? names : applicants.Concat(names);
        }

        if (applicants == null)
        {
            return Task.FromResult(new Dictionary<Guid, string?>());
        }

        return applicants.ToDictionaryAsync(row => row.Id, row => row.Name, cancellationToken);
    }

    public async Task<ArchiveEntry?> FindAsync(Guid owner, Guid id, CancellationToken cancellationToken)
    {
        var record = await QueryOwnedDocuments(owner).Where(row => row.Id == id)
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

        return ToEntry(record.Document) with { Source = record.Source };
    }

    public Task<OriginalFile?> FindSourceAsync(Guid owner, Guid id, CancellationToken cancellationToken)
    {
        return QueryOwnedDocuments(owner).Where(row => row.Id == id).Select(row => row.Source).SingleOrDefaultAsync(cancellationToken);
    }

    public async Task<bool> DeleteAsync(Guid owner, Guid id, CancellationToken cancellationToken)
    {
        return await QueryOwnedDocuments(owner).Where(row => row.Id == id).ExecuteDeleteAsync(cancellationToken) == 1;
    }

    public Task ClearAsync(Guid owner, CancellationToken cancellationToken)
    {
        return QueryOwnedDocuments(owner).ExecuteDeleteAsync(cancellationToken);
    }

    public async Task<bool> TrySaveAsync(RecognitionSubmission submission, CancellationToken cancellationToken)
    {
        RecognizedDocument document = new()
        {
            Id = submission.Id,
            TemplateId = submission.Fields.TemplateId,
            Revision = submission.Fields.Revision,
            Values = JsonSerializer.Serialize(submission.Fields.Values, ServiceJson.Options),
            CreatedBy = submission.Owner,
            Source = submission.Source,
        };
        db.RecognizedDocuments.Add(document);
        try
        {
            await db.SaveChangesAsync(cancellationToken);
            return true;
        }
        catch (DbUpdateException error) when (error.InnerException is PostgresException { SqlState: PostgresErrorCodes.UniqueViolation })
        {
            return await MatchesSavedDocumentAsync(document, cancellationToken);
        }
    }

    internal static void Configure(ModelBuilder model)
    {
        model.HasDbFunction(() => ExtractField("", "")).HasName("jsonb_extract_path_text").IsBuiltIn()
            .HasParameter("values").HasStoreType("jsonb");
        model.HasDbFunction(() => ExtractMetadata(null!, "")).HasName("jsonb_extract_path_text").IsBuiltIn();
        model.HasDbFunction(() => FormatDate(default, "")).HasName("to_char").IsBuiltIn()
            .HasParameter("date").HasStoreType("timestamp without time zone");
    }

    private static ArchiveEntry ToEntry(RecognizedDocument document)
    {
        TemplateVersion version = new(document.TemplateId, document.Revision);
        Dictionary<string, FieldValue> values = JsonSerializer.Deserialize<Dictionary<string, FieldValue>>(document.Values, ServiceJson.Options)
            ?? throw new JsonException("В документе отсутствует набор полей.");
        return new ArchiveEntry(document.Id, version, document.CreatedAt, values);
    }

    private IQueryable<RecognizedDocument> QueryOwnedDocuments(Guid owner)
    {
        return db.RecognizedDocuments.AsNoTracking().Where(row => row.CreatedBy == owner);
    }

    private Task<bool> MatchesSavedDocumentAsync(RecognizedDocument document, CancellationToken cancellationToken)
    {
        OriginalFile? source = document.Source;
        IQueryable<RecognizedDocument> existing = db.RecognizedDocuments.AsNoTracking().Where(
            row =>
            row.Id == document.Id && row.CreatedBy == document.CreatedBy && row.TemplateId == document.TemplateId &&
            row.Revision == document.Revision && row.Values == document.Values);
        if (source is null)
        {
            return existing.AnyAsync(row => row.Source == null, cancellationToken);
        }

        return existing.AnyAsync(
            row => row.Source != null && row.Source.Content == source.Content &&
                row.Source.Filename == source.Filename && row.Source.ContentType == source.ContentType &&
                row.Source.Transcript == source.Transcript,
            cancellationToken);
    }

    private static string VersionKey(ArchiveTemplate template)
    {
        return FormattableString.Invariant($"{template.Version.TemplateId}/{template.Version.Revision}");
    }

    private static string FormatDate(DateTime date, string format)
    {
        throw new NotSupportedException("Форматирование даты выполняется в PostgreSQL.");
    }

    private static string? ExtractMetadata(JsonDocument metadata, string version)
    {
        throw new NotSupportedException("Поиск по версии шаблона выполняется в PostgreSQL.");
    }

    private static string? ExtractField(string values, string? key)
    {
        throw new NotSupportedException("Извлечение поля выполняется в PostgreSQL.");
    }

    private sealed class Applicant
    {
        public Guid Id { get; init; }

        public string? Name { get; init; }
    }
}