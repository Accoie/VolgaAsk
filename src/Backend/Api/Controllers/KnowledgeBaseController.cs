using System.Net.Mime;

using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.UseCases.Knowledge;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Route("api/kb")]
[Authorize(Roles = SessionAuthentication.StaffRoles)]
public sealed class KnowledgeBaseController(ILogger<KnowledgeBaseController> logger) : ControllerBase
{
    private const string ImportConflict = "Документ уже добавлен или список доступных документов изменился.";
    private const string UploadConflict = "Этот PDF уже добавлен или выбранный документ больше недоступен.";
    private const string DeleteConflict = "Документ уже удалён или обрабатывается.";
    private const string PortalFileUnavailable = "Не удалось получить PDF с портала. Повторите попытку позже.";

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

    [HttpPost("catalog/refresh")]
    public async Task<IActionResult> RefreshPortalCatalogAsync(
        [FromServices] RefreshPortalCatalogUseCase refreshCatalog,
        CancellationToken cancellationToken)
    {
        try
        {
            await refreshCatalog.ExecuteAsync(cancellationToken);
            return NoContent();
        }
        catch (Exception error) when (IsPortalUnavailable(error, cancellationToken))
        {
            logger.LogWarning(error, "Ошибка проверки каталога портала");
            return StatusCode(StatusCodes.Status503ServiceUnavailable, "Не удалось проверить портал. Попробуйте позже.");
        }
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

            Response.Headers.XContentTypeOptions = "nosniff";
            Response.Headers.ContentSecurityPolicy = "sandbox";
            Response.Headers.CacheControl = "no-store";
            return File(pdf.Content, MediaTypeNames.Application.Pdf, download ? pdf.Filename : null);
        }
        catch (Exception error) when (IsPortalUnavailable(error, cancellationToken))
        {
            logger.LogWarning(error, "Не удалось открыть документ каталога {CatalogDocumentId}", id);
            return StatusCode(StatusCodes.Status503ServiceUnavailable, PortalFileUnavailable);
        }
    }

    [HttpPost("import")]
    public async Task<IActionResult> ImportPortalDocumentAsync(
        [FromServices] ImportPortalDocumentUseCase importPortalDocument,
        ImportPortalDocumentRequest input,
        CancellationToken cancellationToken)
    {
        if (input.CatalogDocumentId == Guid.Empty)
        {
            return BadRequest(UploadErrors.MissingCatalogDocument);
        }

        try
        {
            Guid? id = await importPortalDocument.ExecuteAsync(input, cancellationToken);
            return id.HasValue ? Accepted(new { id }) : Conflict(ImportConflict);
        }
        catch (PortalVersionChangedException)
        {
            return Conflict("Документ на портале изменился. Откройте новую версию перед обновлением.");
        }
        catch (Exception error) when (IsPortalUnavailable(error, cancellationToken))
        {
            logger.LogWarning(error, "Недоступен документ каталога {CatalogDocumentId}", input.CatalogDocumentId);
            return StatusCode(StatusCodes.Status503ServiceUnavailable, PortalFileUnavailable);
        }
    }

    [HttpPost("upload")]
    [Consumes(MediaTypeNames.Multipart.FormData)]
    [RequestSizeLimit(DocumentUploadRules.MaxKnowledgePdfBytes + UploadLimits.MultipartOverheadBytes)]
    public async Task<IActionResult> UploadKnowledgeDocumentAsync(
        [FromServices] UploadKnowledgeDocumentUseCase uploadKnowledgeDocument,
        [FromForm] UploadKnowledgeDocumentRequest form,
        CancellationToken cancellationToken)
    {
        IFormFile file = form.File;
        if (string.IsNullOrWhiteSpace(form.Title) || form.Date == default)
        {
            return BadRequest(UploadErrors.MissingDocumentDetails);
        }

        if (!DocumentUploadRules.IsValidKnowledgePdf(file.FileName, file.Length))
        {
            return BadRequest(UploadErrors.InvalidKnowledgePdf);
        }

        await using Stream pdf = file.OpenReadStream();
        KnowledgeDocumentUpload upload = new(pdf, file.FileName, form.Title, form.Date, form.EffectiveDate, form.TargetIds);
        Guid? id = await uploadKnowledgeDocument.ExecuteAsync(upload, cancellationToken);
        return id.HasValue ? Accepted(new { id }) : Conflict(UploadConflict);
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
            return File(pdf.Content, MediaTypeNames.Application.Pdf, download ? pdf.Filename : null, enableRangeProcessing: true);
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
        return wasDeletionQueued ? Accepted() : Conflict(DeleteConflict);
    }

    private static bool IsPortalUnavailable(Exception error, CancellationToken cancellationToken)
    {
        if (cancellationToken.IsCancellationRequested)
        {
            return false;
        }

        return error is HttpRequestException or IOException or UnauthorizedAccessException or OperationCanceledException;
    }
}