using Microsoft.AspNetCore.Mvc;

namespace VolgaAsk;

[ApiController]
[Route("api/chats/{chatId:guid}/files")]
public sealed class FilesController(ChatFiles files) : ControllerBase
{
    [HttpGet("sources/{turnId:long}/{documentId:guid}")]
    [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
    public async Task<IActionResult> GetSourceAsync(
        Guid chatId,
        long turnId,
        Guid documentId,
        CancellationToken cancellationToken)
    {
        string? path = await files.FindSourceFileAsync(new ChatKey(User.GetAccountId(), chatId), turnId, documentId, cancellationToken);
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
    public async Task<IActionResult> DownloadAsync(Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        if (await files.FindDownloadAsync(User.GetAccountId(), chatId, fileId, cancellationToken) is not { } download)
        {
            return NotFound();
        }

        return PhysicalFile(
            download.Path,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            download.Filename);
    }

    [HttpPost("{fileId:guid}/review")]
    public async Task<IActionResult> RequestReviewAsync(Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), chatId);
        ReviewStatus? status = await files.RequestReviewAsync(key, fileId, cancellationToken);
        return status is null ? NotFound() : Ok(status);
    }

    [HttpGet("{fileId:guid}/review")]
    [ResponseCache(NoStore = true)]
    public async Task<IActionResult> GetReportAsync(Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        ReviewStatus? result = await files.FindReviewAsync(User.GetAccountId(), chatId, fileId, cancellationToken);
        return result == null ? NotFound() : Ok(result);
    }
}