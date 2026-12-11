using System.ComponentModel.DataAnnotations;
using System.Security.Cryptography;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;
using Npgsql;

namespace VolgaAsk;

public sealed record PortalImport(Guid CatalogId, [Required] string Checksum,
    DateOnly? Date = null, DateOnly? EffectiveDate = null, Guid[]? TargetIds = null);

[ApiController, Route("api/kb"), Authorize(Roles = "Admin,Employee")]
public sealed class KbController(KbStore store, IConfiguration config) : ControllerBase
{
    private const string CatalogDocumentRequired = "Укажите документ из каталога.";
    private const string TitleAndDateRequired = "Укажите официальное название и дату документа.";
    private const string PdfUploadRequired = "Выберите PDF размером до 48 МБ.";
    private const string InvalidPdf = "Файл не является PDF.";
    private const string CatalogImportConflict = "Документ уже добавлен или список доступных документов изменился.";
    private const string PdfUploadConflict = "Этот PDF уже добавлен или выбранный документ больше недоступен.";
    private const string DocumentDeletionConflict = "Документ уже удалён или обрабатывается.";

    private const int Limit = 48 * 1024 * 1024;

    [HttpGet("documents")]
    public Task<List<KbDocument>> Documents(CancellationToken ct) => store.Documents(ct);

    [HttpGet("catalog")]
    public async Task<IActionResult> Catalog(CancellationToken ct) =>
        Ok(new { documents = await store.Catalog(ct), sync = await store.Sync(ct) });

    [HttpPost("import")]
    public async Task<IActionResult> Import(PortalImport input, CancellationToken ct)
    {
        if (input.CatalogId == Guid.Empty) return BadRequest(CatalogDocumentRequired);
        var id = Guid.NewGuid();
        return await store.Enqueue(id, input.TargetIds, () => store.Import(id, input, ct), ct)
            ? Accepted(new { id }) : Conflict(CatalogImportConflict);
    }

    [HttpPost("upload"), Consumes("multipart/form-data"), RequestSizeLimit(Limit + 65536)]
    public async Task<IActionResult> Upload(IFormFile file, [FromForm, MaxLength(500)] string title,
        [FromForm] DateOnly date, [FromForm] DateOnly? effectiveDate, [FromForm] Guid[]? targetIds, CancellationToken ct)
    {
        if (string.IsNullOrWhiteSpace(title) || date == default)
            return BadRequest(TitleAndDateRequired);
        if (file.Length < 5 || file.Length > Limit || !file.FileName.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase))
            return BadRequest(PdfUploadRequired);
        using var stream = new MemoryStream((int)file.Length);
        await file.CopyToAsync(stream, ct);
        var pdf = stream.ToArray();
        if (!pdf.AsSpan().StartsWith("%PDF-"u8)) return BadRequest(InvalidPdf);
        var id = Guid.NewGuid();
        var hash = Convert.ToHexString(SHA256.HashData(pdf)).ToLowerInvariant();
        var filename = Path.GetFileName(file.FileName.Replace('\\', '/'));
        return await store.Enqueue(id, targetIds, () =>
            store.Upload(id, title.Trim(), filename, date, effectiveDate, hash, pdf, ct), ct)
            ? Accepted(new { id }) : Conflict(PdfUploadConflict);
    }

    [HttpGet("documents/{id:guid}/file")]
    public async Task<IActionResult> Open(Guid id, CancellationToken ct)
    {
        var ready = await store.Database.SqlQuery<bool>($"""
            SELECT EXISTS(SELECT 1 FROM kb_documents WHERE id={id} AND status='ready') AS "Value"
            """).SingleAsync(ct);
        var path = Path.Combine(config["KB_ROOT"] ?? "/storage/kb", "raw", $"{id}.pdf");
        if (!ready) return NotFound();
        Response.Headers["X-Content-Type-Options"] = "nosniff";
        Response.Headers.ContentSecurityPolicy = "sandbox";
        try
        {
            var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete);
            return File(stream, "application/pdf", enableRangeProcessing: true);
        }
        catch (FileNotFoundException) { return NotFound(); }
    }

    [HttpDelete("documents/{id:guid}")]
    public async Task<IActionResult> Delete(Guid id, CancellationToken ct) =>
        await store.Delete(id, ct) == 1 ? Accepted() : Conflict(DocumentDeletionConflict);

    [HttpGet("changes")]
    public async Task<IActionResult> Changes(CancellationToken ct)
    {
        var connection = (NpgsqlConnection)store.Database.GetDbConnection();
        await connection.OpenAsync(ct);
        await using var command = new NpgsqlCommand("LISTEN kb_changes", connection);
        await command.ExecuteNonQueryAsync(ct);
        await connection.WaitAsync(15000, ct);
        return NoContent();
    }
}
