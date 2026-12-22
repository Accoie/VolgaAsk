using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.UseCases.Recognition;
using VolgaAsk.Domain.Entities;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Route("api/applications")]
[Authorize(Roles = SessionAuthentication.StaffRoles)]
[ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
public sealed class RecognitionArchiveController : ControllerBase
{
    [HttpGet]
    public async Task<List<RecognitionSummary>> ListRecognitionsAsync(
        [FromServices] ListRecognitionsUseCase listRecognitions,
        [FromQuery] RecognitionArchiveQuery query,
        CancellationToken cancellationToken)
    {
        RecognitionSearchCriteria criteria = new(query.Offset, query.Limit, query.Search?.Trim(), query.UtcOffsetMinutes);
        (List<RecognitionSummary> rows, int total) = await listRecognitions.ExecuteAsync(User.GetAccountId(), criteria, cancellationToken);
        Response.Headers["X-Total-Count"] = total.ToString(System.Globalization.CultureInfo.InvariantCulture);
        return rows;
    }

    [HttpGet("{id:guid}")]
    public async Task<IActionResult> GetRecognitionDetailsAsync(
        [FromServices] GetRecognitionDetailsUseCase getRecognitionDetails,
        Guid id,
        CancellationToken cancellationToken)
    {
        RecognitionDetails? details = await getRecognitionDetails.ExecuteAsync(User.GetAccountId(), id, cancellationToken);
        return details is null ? NotFound() : Ok(details);
    }

    [HttpGet("{id:guid}/source")]
    public async Task<IActionResult> GetRecognitionSourceAsync(
        [FromServices] GetRecognitionSourceUseCase getRecognitionSource,
        Guid id,
        CancellationToken cancellationToken)
    {
        OriginalFile? source = await getRecognitionSource.ExecuteAsync(User.GetAccountId(), id, cancellationToken);
        if (source is null)
        {
            return NotFound();
        }

        Response.Headers.XContentTypeOptions = "nosniff";
        return File(source.Content, source.ContentType, source.Filename);
    }

    [HttpDelete("{id:guid}")]
    public async Task<IActionResult> DeleteRecognitionAsync(
        [FromServices] DeleteRecognitionUseCase deleteRecognition,
        Guid id,
        CancellationToken cancellationToken)
    {
        bool wasDeleted = await deleteRecognition.ExecuteAsync(User.GetAccountId(), id, cancellationToken);
        return wasDeleted ? NoContent() : NotFound();
    }

    [HttpDelete]
    public async Task<IActionResult> ClearRecognitionArchiveAsync(
        [FromServices] ClearRecognitionArchiveUseCase clearRecognitionArchive,
        CancellationToken cancellationToken)
    {
        await clearRecognitionArchive.ExecuteAsync(User.GetAccountId(), cancellationToken);
        return NoContent();
    }
}