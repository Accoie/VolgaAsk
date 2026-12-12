using System.ComponentModel.DataAnnotations;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed record PortalImport(Guid CatalogId,
    DateOnly? Date = null, DateOnly? EffectiveDate = null, Guid[]? TargetIds = null);

[ApiController, Route("api/kb"), Authorize(Roles = "Admin,Employee")]
public sealed class KbController(KbStore store, KbFiles files, IHttpClientFactory clients, ILogger<KbController> logger) : ControllerBase
{
    private const string CatalogDocumentRequired = "Укажите документ из каталога.";
    private const string TitleAndDateRequired = "Укажите официальное название и дату документа.";
    private const string PdfUploadRequired = "Выберите PDF размером до 48 МБ.";
    private const string PortalDownloadFailed = "Не удалось загрузить PDF с портала университета.";
    private const string CatalogImportConflict = "Документ уже добавлен или список доступных документов изменился.";
    private const string PdfUploadConflict = "Этот PDF уже добавлен или выбранный документ больше недоступен.";
    private const string DocumentDeletionConflict = "Документ уже удалён или обрабатывается.";

    private const int MultipartOverheadBytes = 64 * 1024;
    public const string PortalClient = "kb-portal";
    private static readonly TimeSpan StatusRefreshInterval = TimeSpan.FromSeconds(5);

    [HttpGet("documents")]
    public Task<List<KbDocument>> Documents(CancellationToken ct) => store.Documents(ct);

    [HttpGet("catalog")]
    public async Task<IActionResult> Catalog(CancellationToken ct) =>
        Ok(new { documents = await store.Catalog(ct), sync = await store.Sync(ct) });

    [HttpGet("catalog/{id:guid}/file")]
    public async Task<IActionResult> OpenCatalogPdf(Guid id, [FromQuery] bool download, CancellationToken ct)
    {
        var catalog = await store.FindAvailableCatalogDocument(id, ct);
        if (catalog is null) return NotFound();

        try
        {
            using var client = clients.CreateClient(PortalClient);
            var pdf = await files.DownloadPreview(catalog.Url, client, ct);
            Response.Headers["X-Content-Type-Options"] = "nosniff";
            Response.Headers.ContentSecurityPolicy = "sandbox";
            Response.Headers.CacheControl = "no-store";
            return File(pdf, "application/pdf", download ? KbFiles.DownloadFilename(catalog.Filename) : null);
        }
        catch (Exception error) when (!ct.IsCancellationRequested &&
            error is HttpRequestException or IOException or InvalidDataException or OperationCanceledException)
        {
            logger.LogWarning(error, "Не удалось открыть документ каталога {CatalogId}", id);
            return StatusCode(StatusCodes.Status502BadGateway, PortalDownloadFailed);
        }
    }

    [HttpPost("import")]
    public async Task<IActionResult> Import(PortalImport input, CancellationToken ct)
    {
        if (input.CatalogId == Guid.Empty) return BadRequest(CatalogDocumentRequired);
        var catalog = await store.FindAvailableCatalogDocument(input.CatalogId, ct);
        if (catalog is null) return Conflict(CatalogImportConflict);

        var id = Guid.NewGuid();
        string checksum;
        try
        {
            using var client = clients.CreateClient(PortalClient);
            checksum = await files.Download(id, catalog.Url, client, ct);
        }
        catch (Exception error) when (!ct.IsCancellationRequested &&
            error is HttpRequestException or IOException or InvalidDataException or OperationCanceledException)
        {
            logger.LogWarning(error, "Не удалось скачать документ каталога {CatalogId}", input.CatalogId);
            return StatusCode(StatusCodes.Status502BadGateway, PortalDownloadFailed);
        }
        return await RegisterSavedPdf(id, catalog.Title, KbFiles.FilenameMetadata(catalog.Filename), checksum, input.Date,
            input.EffectiveDate, input.TargetIds, catalog, ct)
            ? Accepted(new { id }) : Conflict(CatalogImportConflict);
    }

    [HttpPost("upload"), Consumes("multipart/form-data"), RequestSizeLimit(KbFiles.MaxPdfBytes + MultipartOverheadBytes)]
    public async Task<IActionResult> Upload(IFormFile file, [FromForm, MaxLength(500)] string title,
        [FromForm] DateOnly date, [FromForm] DateOnly? effectiveDate, [FromForm] Guid[]? targetIds, CancellationToken ct)
    {
        if (string.IsNullOrWhiteSpace(title) || date == default)
            return BadRequest(TitleAndDateRequired);
        if (file.Length == 0 || file.Length > KbFiles.MaxPdfBytes || !file.FileName.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase))
            return BadRequest(PdfUploadRequired);

        var id = Guid.NewGuid();
        var filename = KbFiles.FilenameMetadata(file.FileName);
        await using var pdf = file.OpenReadStream();
        var checksum = await files.Save(id, pdf, ct);
        return await RegisterSavedPdf(id, title.Trim(), filename, checksum, date, effectiveDate, targetIds, null, ct)
            ? Accepted(new { id }) : Conflict(PdfUploadConflict);
    }

    [HttpGet("documents/{id:guid}/file")]
    public async Task<IActionResult> Open(Guid id, [FromQuery] bool download, CancellationToken ct)
    {
        var filename = await store.Database.SqlQuery<string>($"""
            SELECT filename AS "Value" FROM kb_documents WHERE id={id} AND status='ready'
            """).SingleOrDefaultAsync(ct);
        var path = files.Original(id);
        if (filename is null) return NotFound();
        Response.Headers["X-Content-Type-Options"] = "nosniff";
        Response.Headers.ContentSecurityPolicy = "sandbox";
        try
        {
            var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete);
            return File(stream, "application/pdf", download ? KbFiles.DownloadFilename(filename) : null,
                enableRangeProcessing: true);
        }
        catch (FileNotFoundException) { return NotFound(); }
    }

    [HttpDelete("documents/{id:guid}")]
    public async Task<IActionResult> Delete(Guid id, CancellationToken ct) =>
        await store.Delete(id, ct) == 1 ? Accepted() : Conflict(DocumentDeletionConflict);

    [HttpGet("changes")]
    public async Task<IActionResult> Changes(CancellationToken ct)
    {
        await Task.Delay(StatusRefreshInterval, ct);
        return NoContent();
    }

    private async Task<bool> RegisterSavedPdf(Guid id, string title, string filename, string checksum, DateOnly? date,
        DateOnly? effectiveDate, Guid[]? targetIds, PortalDocument? catalog, CancellationToken ct)
    {
        try
        {
            if (await store.Register(id, title, filename, checksum, date, effectiveDate, targetIds, catalog, ct))
                return true;
        }
        catch
        {
            try
            {
                await store.RemoveUnregisteredFile(id, CancellationToken.None);
            }
            catch (Exception error)
            {
                logger.LogWarning(error, "Проверка оставшегося PDF {DocumentId} отложена", id);
            }
            throw;
        }
        System.IO.File.Delete(files.Original(id));
        return false;
    }
}
