using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

[ApiController, Route("api/chats/{chatId:guid}/files")]
public sealed class FilesController(AppDb db, Documents documents, IHttpClientFactory clients) : ControllerBase
{
    private IQueryable<Turn> Owned(Guid chatId, Guid fileId) => db.Turns.Where(t =>
        t.ChatId == chatId && t.FileId == fileId && db.Chats.Any(c => c.Id == chatId && c.OwnerId == User.AccountId()));

    [HttpGet("{fileId:guid}")]
    public async Task<IActionResult> Download(Guid chatId, Guid fileId, CancellationToken ct)
    {
        var turn = await Owned(chatId, fileId).SingleOrDefaultAsync(ct);
        var path = Documents.PathFor(chatId, fileId);
        if (turn == null || !System.IO.File.Exists(path)) return NotFound();
        return PhysicalFile(path, "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            turn.DocumentTitle + ".docx");
    }

    [HttpPost("{fileId:guid}/review")]
    public async Task<ActionResult<ReviewReport>> Review(Guid chatId, Guid fileId, ReviewPermission input, CancellationToken ct)
    {
        var turn = await Owned(chatId, fileId).SingleOrDefaultAsync(ct);
        if (turn == null) return NotFound();
        if (turn.Report == string.Empty) return Conflict("Проверка уже выполняется.");
        string report;
        try
        {
            report = await documents.Review(chatId, fileId, input.AllowExternal, ct);
        }
        catch (ReviewException error)
        {
            return UnprocessableEntity(error.Message);
        }
        turn.SetReport(report);
        await db.SaveChangesAsync(ct);
        return new ReviewReport(report);
    }

    [HttpGet("{fileId:guid}/review")]
    [ResponseCache(NoStore = true)]
    public async Task<IActionResult> Report(Guid chatId, Guid fileId, CancellationToken ct)
    {
        var result = await Owned(chatId, fileId).Select(t => new { t.Report }).SingleOrDefaultAsync(ct);
        return result == null ? NotFound() : Ok(result);
    }

    [HttpGet("{fileId:guid}/preview")]
    public async Task<IActionResult> Preview(Guid chatId, Guid fileId, CancellationToken ct)
    {
        var path = Documents.PathFor(chatId, fileId);
        if (!await Owned(chatId, fileId).AnyAsync(ct) || !System.IO.File.Exists(path))
            return NotFound();
        await using var stream = System.IO.File.OpenRead(path);
        using var client = clients.CreateClient("generator");
        using var content = new StreamContent(stream);
        using var response = await client.PostAsync("preview-pdf", content, ct);
        if (!response.IsSuccessStatusCode)
            return StatusCode((int)response.StatusCode, "Не удалось открыть предпросмотр PDF.");
        Response.Headers.CacheControl = "private, no-store";
        return File(await response.Content.ReadAsByteArrayAsync(ct), "application/pdf");
    }
}
