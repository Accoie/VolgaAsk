using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.UseCases.Documents;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Route("api/chats/{chatId:guid}/files")]
public sealed class ChatFilesController : ControllerBase
{
    [HttpGet("sources/{turnId:long}/{documentId:guid}")]
    [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
    public async Task<IActionResult> OpenAnswerSourceAsync(
        [FromServices] FindSourceFileUseCase findSourceFile,
        Guid chatId,
        long turnId,
        Guid documentId,
        CancellationToken cancellationToken)
    {
        string? path = await findSourceFile.ExecuteAsync(new ChatKey(User.GetAccountId(), chatId), turnId, documentId, cancellationToken);
        if (path is null)
        {
            return NotFound();
        }

        Response.Headers["X-Content-Type-Options"] = "nosniff";
        Response.Headers.ContentSecurityPolicy = "default-src 'none'; frame-ancestors 'none'";
        return PhysicalFile(path, "application/pdf", enableRangeProcessing: true);
    }

    [HttpGet("{fileId:guid}")]
    [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
    public async Task<IActionResult> DownloadDocumentAsync(
        [FromServices] DownloadDocumentUseCase downloadDocument,
        Guid chatId,
        Guid fileId,
        CancellationToken cancellationToken)
    {
        if (await downloadDocument.ExecuteAsync(User.GetAccountId(), chatId, fileId, cancellationToken) is not { } download)
        {
            return NotFound();
        }

        return PhysicalFile(
            download.Path,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            download.Filename);
    }

    [HttpPost("{fileId:guid}/review")]
    public async Task<IActionResult> RequestDocumentReviewAsync(
        [FromServices] RequestDocumentReviewUseCase requestDocumentReview,
        Guid chatId,
        Guid fileId,
        CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), chatId);
        DocumentReviewStatus? status = await requestDocumentReview.ExecuteAsync(key, fileId, cancellationToken);
        return status is null ? NotFound() : Ok(status);
    }

    [HttpGet("{fileId:guid}/review")]
    [ResponseCache(NoStore = true)]
    public async Task<IActionResult> GetDocumentReviewAsync(
        [FromServices] GetDocumentReviewUseCase getDocumentReview,
        Guid chatId,
        Guid fileId,
        CancellationToken cancellationToken)
    {
        DocumentReviewStatus? result = await getDocumentReview.ExecuteAsync(User.GetAccountId(), chatId, fileId, cancellationToken);
        return result == null ? NotFound() : Ok(result);
    }
}