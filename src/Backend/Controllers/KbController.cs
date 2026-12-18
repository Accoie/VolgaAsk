using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace VolgaAsk;

[ApiController]
[Route("api/kb")]
[Authorize(Roles = Auth.StaffRoles)]
public sealed class KbController(KnowledgeLibrary library, ILogger<KbController> logger) : ControllerBase
{
    private const string PortalDownloadFailed = "Не удалось загрузить PDF с портала университета.";

    private const int MultipartOverheadBytes = 64 * 1024;
    private static readonly TimeSpan StatusRefreshInterval = TimeSpan.FromSeconds(5);

    [HttpGet("targets")]
    public Task<List<AmendmentTarget>> GetTargetsAsync([FromQuery] ListWindow window, CancellationToken cancellationToken)
    {
        return library.GetTargetsAsync(window, cancellationToken);
    }

    [HttpGet("browse")]
    public Task<KnowledgePage> GetPageAsync([FromQuery] KnowledgeFilter filter, CancellationToken cancellationToken)
    {
        return library.GetPageAsync(filter, cancellationToken);
    }

    [HttpGet("documents")]
    public Task<List<KbDocument>> GetDocumentsAsync([FromQuery] ListWindow window, CancellationToken cancellationToken)
    {
        return library.GetDocumentsAsync(window, cancellationToken);
    }

    [HttpGet("catalog")]
    public async Task<IActionResult> GetCatalogAsync([FromQuery] ListWindow window, CancellationToken cancellationToken)
    {
        return Ok(await library.GetCatalogAsync(window, cancellationToken));
    }

    [HttpGet("catalog/{id:guid}/file")]
    public async Task<IActionResult> OpenCatalogPdfAsync(Guid id, [FromQuery] bool download, CancellationToken cancellationToken)
    {
        try
        {
            PdfContent? pdf = await library.PreviewAsync(id, cancellationToken);
            if (pdf == null)
            {
                return NotFound();
            }

            Response.Headers["X-Content-Type-Options"] = "nosniff";
            Response.Headers.ContentSecurityPolicy = "sandbox";
            Response.Headers.CacheControl = "no-store";
            return File(pdf.Content, "application/pdf", download ? pdf.Filename : null);
        }
        catch (Exception error) when (IsDownloadFailure(error, cancellationToken))
        {
            logger.LogWarning(error, "Не удалось открыть документ каталога {CatalogId}", id);
            return StatusCode(StatusCodes.Status502BadGateway, PortalDownloadFailed);
        }
    }

    [HttpPost("import")]
    public async Task<IActionResult> ImportAsync(PortalImport input, CancellationToken cancellationToken)
    {
        if (input.CatalogId == Guid.Empty)
        {
            return BadRequest("Укажите документ из каталога.");
        }

        try
        {
            Guid? id = await library.ImportAsync(input, cancellationToken);
            return id.HasValue ? Accepted(new { id }) : Conflict("Документ уже добавлен или список доступных документов изменился.");
        }
        catch (Exception error) when (IsDownloadFailure(error, cancellationToken))
        {
            logger.LogWarning(error, "Не удалось скачать документ каталога {CatalogId}", input.CatalogId);
            return StatusCode(StatusCodes.Status502BadGateway, PortalDownloadFailed);
        }
    }

    [HttpPost("upload")]
    [Consumes("multipart/form-data")]
    [RequestSizeLimit(IPdfFiles.MaxPdfBytes + MultipartOverheadBytes)]
    public async Task<IActionResult> UploadAsync([FromForm] UploadForm form, CancellationToken cancellationToken)
    {
        IFormFile file = form.File;
        if (string.IsNullOrWhiteSpace(form.Title) || form.Date == default)
        {
            return BadRequest("Укажите официальное название и дату документа.");
        }

        bool isPdf = file.FileName.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase);
        if (!isPdf || file.Length is 0 or > IPdfFiles.MaxPdfBytes)
        {
            return BadRequest("Выберите PDF размером до 48 МБ.");
        }

        await using Stream pdf = file.OpenReadStream();
        PdfUpload upload = new(pdf, file.FileName, form.Title, form.Date, form.EffectiveDate, form.TargetIds);
        Guid? id = await library.UploadAsync(upload, cancellationToken);
        return id.HasValue ? Accepted(new { id }) : Conflict("Этот PDF уже добавлен или выбранный документ больше недоступен.");
    }

    [HttpGet("documents/{id:guid}/file")]
    public async Task<IActionResult> OpenAsync(Guid id, [FromQuery] bool download, CancellationToken cancellationToken)
    {
        try
        {
            PdfContent? pdf = await library.OpenAsync(id, cancellationToken);
            if (pdf == null)
            {
                return NotFound();
            }

            Response.Headers.XContentTypeOptions = "nosniff";
            Response.Headers.ContentSecurityPolicy = "sandbox";
            return File(pdf.Content, "application/pdf", download ? pdf.Filename : null, enableRangeProcessing: true);
        }
        catch (FileNotFoundException)
        {
            return NotFound();
        }
    }

    [HttpDelete("documents/{id:guid}")]
    public async Task<IActionResult> DeleteAsync(Guid id, CancellationToken cancellationToken)
    {
        bool deleted = await library.DeleteAsync(id, cancellationToken);
        return deleted ? Accepted() : Conflict("Документ уже удалён или обрабатывается.");
    }

    [HttpGet("changes")]
    public async Task<IActionResult> WaitForChangesAsync(CancellationToken cancellationToken)
    {
        await Task.Delay(StatusRefreshInterval, cancellationToken);
        return NoContent();
    }

    private static bool IsDownloadFailure(Exception error, CancellationToken cancellationToken)
    {
        if (cancellationToken.IsCancellationRequested)
        {
            return false;
        }

        return error is HttpRequestException or IOException or InvalidDataException or OperationCanceledException;
    }
}