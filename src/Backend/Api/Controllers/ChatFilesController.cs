using System.Net.Mime;

using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
using VolgaAsk.Application.Contracts;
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
        [FromRoute] AnswerSourceRoute route,
        CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), route.ChatId);
        AnswerSourceQuery query = new(key, route.TurnId, route.DocumentId);
        string? path = await findSourceFile.ExecuteAsync(query, cancellationToken);
        if (path is null)
        {
            return NotFound();
        }

        Response.Headers.XContentTypeOptions = "nosniff";
        Response.Headers.ContentSecurityPolicy = "default-src 'none'; frame-ancestors 'none'";
        return PhysicalFile(path, MediaTypeNames.Application.Pdf, enableRangeProcessing: true);
    }

    [HttpGet("{fileId:guid}")]
    [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
    public async Task<IActionResult> DownloadDocumentAsync(
        [FromServices] DownloadDocumentUseCase downloadDocument,
        [FromRoute] ChatFileKey route,
        CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), route.ChatId);
        (string Path, string Filename)? result = await downloadDocument.ExecuteAsync(key, route.FileId, cancellationToken);
        if (result is not { } download)
        {
            return NotFound();
        }

        return PhysicalFile(
            download.Path,
            DocumentMediaTypes.Docx,
            download.Filename);
    }

    [HttpPost("{fileId:guid}/review")]
    public async Task<IActionResult> RequestDocumentReviewAsync(
        [FromServices] RequestDocumentReviewUseCase requestDocumentReview,
        [FromRoute] ChatFileKey route,
        CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), route.ChatId);
        DocumentReviewStatus? status = await requestDocumentReview.ExecuteAsync(key, route.FileId, cancellationToken);
        return status is null ? NotFound() : Ok(status);
    }

    [HttpGet("{fileId:guid}/review")]
    [ResponseCache(NoStore = true)]
    public async Task<IActionResult> GetDocumentReviewAsync(
        [FromServices] GetDocumentReviewUseCase getDocumentReview,
        [FromRoute] ChatFileKey route,
        CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), route.ChatId);
        DocumentReviewStatus? result = await getDocumentReview.ExecuteAsync(key, route.FileId, cancellationToken);
        return result == null ? NotFound() : Ok(result);
    }
}