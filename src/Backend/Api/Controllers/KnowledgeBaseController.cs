using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Application.UseCases.Knowledge;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Route("api/kb")]
[Authorize(Roles = SessionAuthentication.StaffRoles)]
public sealed class KnowledgeBaseController(ILogger<KnowledgeBaseController> logger) : ControllerBase
{
    private const string PortalDownloadFailed = "Не удалось загрузить PDF с портала университета.";

    private const int MultipartOverheadBytes = 64 * 1024;

    [HttpGet("targets")]
    public Task<List<AmendmentTarget>> ListAmendmentTargetsAsync(
        [FromServices] ListAmendmentTargetsUseCase listAmendmentTargets,
        [FromQuery] PaginationOptions window,
        CancellationToken cancellationToken)
    {
        return listAmendmentTargets.ExecuteAsync(window, cancellationToken);
    }

    [HttpGet("browse")]
    public Task<KnowledgePage> GetKnowledgePageAsync(
        [FromServices] GetKnowledgePageUseCase getKnowledgePage,
        [FromQuery] KnowledgeFilter filter,
        CancellationToken cancellationToken)
    {
        return getKnowledgePage.ExecuteAsync(filter, cancellationToken);
    }

    [HttpGet("documents")]
    public Task<List<KnowledgeDocumentSummary>> ListKnowledgeDocumentsAsync(
        [FromServices] ListKnowledgeDocumentsUseCase listKnowledgeDocuments,
        [FromQuery] PaginationOptions window,
        CancellationToken cancellationToken)
    {
        return listKnowledgeDocuments.ExecuteAsync(window, cancellationToken);
    }

    [HttpGet("catalog")]
    public async Task<IActionResult> GetPortalCatalogAsync(
        [FromServices] GetPortalCatalogUseCase getPortalCatalog,
        [FromQuery] PaginationOptions window,
        CancellationToken cancellationToken)
    {
        return Ok(await getPortalCatalog.ExecuteAsync(window, cancellationToken));
    }

    [HttpGet("catalog/{id:guid}/file")]
    public async Task<IActionResult> OpenCatalogPdfAsync(
        [FromServices] PreviewPortalDocumentUseCase previewPortalDocument,
        Guid id,
        [FromQuery] bool download,
        CancellationToken cancellationToken)
    {
        try
        {
            PdfContent? pdf = await previewPortalDocument.ExecuteAsync(id, cancellationToken);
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
    public async Task<IActionResult> ImportPortalDocumentAsync(
        [FromServices] ImportPortalDocumentUseCase importPortalDocument,
        ImportPortalDocumentRequest input,
        CancellationToken cancellationToken)
    {
        if (input.CatalogId == Guid.Empty)
        {
            return BadRequest("Укажите документ из каталога.");
        }

        try
        {
            Guid? id = await importPortalDocument.ExecuteAsync(input, cancellationToken);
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
    [RequestSizeLimit(IPdfFileStorage.MaxPdfSizeBytes + MultipartOverheadBytes)]
    public async Task<IActionResult> UploadKnowledgeDocumentAsync(
        [FromServices] UploadKnowledgeDocumentUseCase uploadKnowledgeDocument,
        [FromForm] UploadKnowledgeDocumentRequest form,
        CancellationToken cancellationToken)
    {
        IFormFile file = form.File;
        if (string.IsNullOrWhiteSpace(form.Title) || form.Date == default)
        {
            return BadRequest("Укажите официальное название и дату документа.");
        }

        bool isPdf = file.FileName.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase);
        if (!isPdf || file.Length is 0 or > IPdfFileStorage.MaxPdfSizeBytes)
        {
            return BadRequest("Выберите PDF размером до 48 МБ.");
        }

        await using Stream pdf = file.OpenReadStream();
        KnowledgeDocumentUpload upload = new(pdf, file.FileName, form.Title, form.Date, form.EffectiveDate, form.TargetIds);
        Guid? id = await uploadKnowledgeDocument.ExecuteAsync(upload, cancellationToken);
        return id.HasValue ? Accepted(new { id }) : Conflict("Этот PDF уже добавлен или выбранный документ больше недоступен.");
    }

    [HttpGet("documents/{id:guid}/file")]
    public async Task<IActionResult> OpenKnowledgeDocumentAsync(
        [FromServices] OpenKnowledgeDocumentUseCase openKnowledgeDocument,
        Guid id,
        [FromQuery] bool download,
        CancellationToken cancellationToken)
    {
        try
        {
            PdfContent? pdf = await openKnowledgeDocument.ExecuteAsync(id, cancellationToken);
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
    public async Task<IActionResult> RequestDocumentDeletionAsync(
        [FromServices] RequestKnowledgeDocumentDeletionUseCase requestDeletion,
        Guid id,
        CancellationToken cancellationToken)
    {
        bool wasDeletionQueued = await requestDeletion.ExecuteAsync(id, cancellationToken);
        return wasDeletionQueued ? Accepted() : Conflict("Документ уже удалён или обрабатывается.");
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