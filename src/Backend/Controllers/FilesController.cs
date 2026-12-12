using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

[ApiController, Route("api/chats/{chatId:guid}/files")]
public sealed class FilesController(AppDb db) : ControllerBase
{
    private IQueryable<Turn> Owned(Guid chatId, Guid fileId) => db.Turns.Where(t =>
        t.ChatId == chatId && t.FileId == fileId && db.Chats.Any(c => c.Id == chatId && c.OwnerId == User.AccountId()));

    [HttpGet("{fileId:guid}")]
    [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
    public async Task<IActionResult> Download(Guid chatId, Guid fileId, CancellationToken ct)
    {
        var turn = await Owned(chatId, fileId).SingleOrDefaultAsync(ct);
        var path = Documents.PathFor(chatId, fileId);
        if (turn == null || !System.IO.File.Exists(path)) return NotFound();
        return PhysicalFile(path, "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            turn.DocumentTitle + ".docx");
    }

    [HttpGet("{fileId:guid}/review")]
    [ResponseCache(NoStore = true)]
    public async Task<IActionResult> Report(Guid chatId, Guid fileId, CancellationToken ct)
    {
        var result = await Owned(chatId, fileId).Select(t => new { t.Report }).SingleOrDefaultAsync(ct);
        return result == null ? NotFound() : Ok(result);
    }

}
