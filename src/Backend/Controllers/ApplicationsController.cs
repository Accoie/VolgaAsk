using System.Text.Json;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed record ApplicationField(string Key, string Caption, JsonElement Value);
public sealed record SourceDetails(string Filename, string ContentType, string Transcript);
public sealed record ApplicationDetails(Guid Id, string Title, DateTimeOffset CreatedAt, List<ApplicationField> Fields,
    SourceDetails? Source = null);
public sealed record ArchivedField(string TemplateId, int Revision, string Title, string Key, string Caption);

[ApiController, Route("api/applications"), Authorize(Roles = "Admin,Employee")]
[ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
public sealed class ApplicationsController(AppDb db, KbStore catalog) : ControllerBase
{
    [HttpGet]
    public async Task<IActionResult> List(CancellationToken ct)
    {
        var documents = await OwnDocuments().OrderByDescending(row => row.CreatedAt).ToListAsync(ct);
        var definitions = await Definitions(documents, ct);
        return Ok(documents.Select(document => {
            var details = Describe(document, definitions);
            var applicant = details.Fields.FirstOrDefault(field =>
                field.Value.ValueKind == JsonValueKind.String && IsApplicantCaption(field.Caption));
            return new { details.Id, details.Title, details.CreatedAt, Applicant = applicant?.Value.GetString() };
        }));
    }

    [HttpGet("{id:guid}")]
    public async Task<IActionResult> Get(Guid id, CancellationToken ct)
    {
        var result = await OwnDocuments().Where(row => row.Id == id).Select(row => new {
            Document = row,
            Source = row.Source == null ? null : new SourceDetails(row.Source.Filename, row.Source.ContentType, row.Source.Transcript)
        }).SingleOrDefaultAsync(ct);
        if (result is null) return NotFound();
        var details = Describe(result.Document, await Definitions([result.Document], ct));
        return Ok(details with { Source = result.Source });
    }

    [HttpGet("{id:guid}/source")]
    public async Task<IActionResult> Source(Guid id, CancellationToken ct)
    {
        var source = await OwnDocuments().Where(row => row.Id == id).Select(row => row.Source).SingleOrDefaultAsync(ct);
        if (source is null) return NotFound();
        Response.Headers.XContentTypeOptions = "nosniff";
        return File(source.Content, source.ContentType, source.Filename);
    }

    [HttpDelete("{id:guid}")]
    public async Task<IActionResult> Delete(Guid id, CancellationToken ct)
    {
        var deleted = await OwnDocuments().Where(row => row.Id == id).ExecuteDeleteAsync(ct);
        return deleted == 0 ? NotFound() : NoContent();
    }

    [HttpDelete]
    public async Task<IActionResult> Clear(CancellationToken ct)
    {
        await OwnDocuments().ExecuteDeleteAsync(ct);
        return NoContent();
    }

    private IQueryable<RecognizedDocument> OwnDocuments()
    {
        var employee = User.AccountId();
        return db.RecognizedDocuments.AsNoTracking().Where(row => row.CreatedBy == employee);
    }

    private async Task<ILookup<(string, int), ArchivedField>> Definitions(List<RecognizedDocument> documents, CancellationToken ct)
    {
        var ids = documents.Select(row => row.TemplateId).Distinct().ToArray();
        List<ArchivedField> fields = ids.Length == 0 ? [] : await catalog.Database.SqlQuery<ArchivedField>($"""
            SELECT v.template_id AS "TemplateId", v.revision AS "Revision", v.title AS "Title",
                   c.key AS "Key", coalesce((c.definition || b.overrides)->>'label', c.key) AS "Caption"
            FROM form_versions v
            JOIN form_template_components b USING (template_id, revision)
            JOIN form_components c ON c.key = b.component_key
            WHERE v.template_id = ANY({ids})
            ORDER BY b.position
            """).ToListAsync(ct);
        return fields.ToLookup(field => (field.TemplateId, field.Revision));
    }

    private static ApplicationDetails Describe(RecognizedDocument document, ILookup<(string, int), ArchivedField> definitions)
    {
        var fields = definitions[(document.TemplateId, document.Revision)];
        var values = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(document.Values)!;
        var entries = new List<ApplicationField>();
        foreach (var field in fields)
            if (values.Remove(field.Key, out var value))
                entries.Add(new(field.Key, field.Caption, value));
        entries.AddRange(values.Select(pair => new ApplicationField(pair.Key, pair.Key, pair.Value)));
        return new(document.Id, fields.FirstOrDefault()?.Title ?? document.TemplateId, document.CreatedAt, entries);
    }

    private static bool IsApplicantCaption(string caption)
    {
        var label = caption.ToLowerInvariant().Replace(".", "").Trim();
        return label is "фио" or "фио полностью" or "фио студента" or "фио заявителя" or "фамилия имя отчество";
    }
}
