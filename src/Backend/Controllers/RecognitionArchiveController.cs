using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace VolgaAsk;

[ApiController]
[Route("api/applications")]
[Authorize(Roles = Auth.StaffRoles)]
[ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
public sealed class RecognitionArchiveController(RecognitionArchive archive) : ControllerBase
{
    [HttpGet]
    public async Task<List<RecognitionSummary>> ListAsync([FromQuery] ArchiveQuery query, CancellationToken cancellationToken)
    {
        ArchivePage page = new(query.Offset, query.Limit, query.Search?.Trim(), query.UtcOffsetMinutes);
        (List<RecognitionSummary> rows, int total) = await archive.ListAsync(User.GetAccountId(), page, cancellationToken);
        Response.Headers["X-Total-Count"] = total.ToString(System.Globalization.CultureInfo.InvariantCulture);
        return rows;
    }

    [HttpGet("{id:guid}")]
    public async Task<IActionResult> GetAsync(Guid id, CancellationToken cancellationToken)
    {
        RecognitionDetails? details = await archive.FindAsync(User.GetAccountId(), id, cancellationToken);
        return details is null ? NotFound() : Ok(details);
    }

    [HttpGet("{id:guid}/source")]
    public async Task<IActionResult> GetSourceAsync(Guid id, CancellationToken cancellationToken)
    {
        OriginalFile? source = await archive.FindSourceAsync(User.GetAccountId(), id, cancellationToken);
        if (source is null)
        {
            return NotFound();
        }

        Response.Headers.XContentTypeOptions = "nosniff";
        return File(source.Content, source.ContentType, source.Filename);
    }

    [HttpDelete("{id:guid}")]
    public async Task<IActionResult> DeleteAsync(Guid id, CancellationToken cancellationToken)
    {
        bool deleted = await archive.DeleteAsync(User.GetAccountId(), id, cancellationToken);
        return deleted ? NoContent() : NotFound();
    }

    [HttpDelete]
    public async Task<IActionResult> ClearAsync(CancellationToken cancellationToken)
    {
        await archive.ClearAsync(User.GetAccountId(), cancellationToken);
        return NoContent();
    }
}