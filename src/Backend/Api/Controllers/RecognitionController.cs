using System.Net.Mime;
using System.Text.Json;

using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Application.UseCases.Recognition;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.ValueObjects.Recognition;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Route("api/recognition")]
[Authorize(Roles = SessionAuthentication.StaffRoles)]
public sealed class RecognitionController(
    IDocumentRecognitionClient recognizer,
    ConfirmRecognitionUseCase confirmation) : ControllerBase
{
    private const string ConfirmationConflict = "Эта запись уже сохранена с другими значениями.";

    [HttpPost]
    [RecognitionFileTypes]
    [RequestSizeLimit(DocumentUploadRules.MaxRecognitionBytes)]
    public async Task<IActionResult> RecognizeDocumentAsync(CancellationToken cancellationToken)
    {
        if (Request.ContentLength is <= 0 or > DocumentUploadRules.MaxRecognitionBytes)
        {
            return BadRequest(UploadErrors.InvalidRecognitionFile);
        }

        string? contentType = RecognitionMediaTypes.GetSupportedType(Request.ContentType);
        if (contentType is null)
        {
            return BadRequest(UploadErrors.InvalidRecognitionFile);
        }

        Task<byte[]> recognition = recognizer.RecognizeDocumentAsync(Request.Body, contentType, cancellationToken);
        return await CreateRecognitionResponseAsync(recognition);
    }

    [HttpPost("extract")]
    [RequestSizeLimit(UploadLimits.MaxRecognitionFieldsBytes)]
    public async Task<IActionResult> ExtractFieldsAsync(ExtractRecognitionFieldsRequest input, CancellationToken cancellationToken)
    {
        return await CreateRecognitionResponseAsync(recognizer.ExtractFieldsAsync(input, cancellationToken));
    }

    [HttpPost("validate")]
    [RequestSizeLimit(UploadLimits.MaxRecognitionFieldsBytes)]
    public async Task<IActionResult> ValidateRecognitionAsync(RecognitionFieldsRequest input, CancellationToken cancellationToken)
    {
        return await CreateRecognitionResponseAsync(recognizer.ValidateRecognitionAsync(input, cancellationToken));
    }

    [HttpPut("{id:guid}/source")]
    [Consumes(MediaTypeNames.Multipart.FormData)]
    [RequestSizeLimit(DocumentUploadRules.MaxRecognitionBytes + UploadLimits.RecognitionMetadataBytes)]
    public async Task<IActionResult> ConfirmRecognitionWithSourceAsync(
        Guid id,
        [FromForm] ConfirmRecognitionUploadRequest upload,
        CancellationToken cancellationToken)
    {
        string? mediaType = RecognitionMediaTypes.GetSupportedType(upload.File.ContentType);
        if (mediaType is null)
        {
            return BadRequest(UploadErrors.InvalidRecognitionFile);
        }

        if (upload.ValidateSource() is string error)
        {
            return BadRequest(error);
        }

        RecognitionFieldsRequest? input = ParseRecognitionFields(upload.Fields);
        if (input is null || !TryValidateModel(input))
        {
            return BadRequest();
        }

        OriginalFile source = await upload.ReadOriginalFileAsync(id, mediaType, cancellationToken);
        RecognitionSubmission submission = CreateSubmission(id, input, source);
        return await SaveConfirmedRecognitionAsync(submission, cancellationToken);
    }

    [HttpPut("{id:guid}")]
    [RequestSizeLimit(UploadLimits.MaxRecognitionFieldsBytes)]
    public Task<IActionResult> ConfirmRecognitionAsync(Guid id, RecognitionFieldsRequest input, CancellationToken cancellationToken)
    {
        RecognitionSubmission submission = CreateSubmission(id, input, null);
        return SaveConfirmedRecognitionAsync(submission, cancellationToken);
    }

    private static RecognitionFieldsRequest? ParseRecognitionFields(string fields)
    {
        try
        {
            return JsonSerializer.Deserialize<RecognitionFieldsRequest>(fields, CoreServiceJson.Options);
        }
        catch (JsonException)
        {
            return null;
        }
    }

    private RecognitionSubmission CreateSubmission(Guid id, RecognitionFieldsRequest input, OriginalFile? source)
    {
        RecognitionFields fields = new(input.TemplateId, input.Revision, input.Values);
        return new RecognitionSubmission(User.GetAccountId(), id, fields, source);
    }

    private async Task<IActionResult> SaveConfirmedRecognitionAsync(RecognitionSubmission submission, CancellationToken cancellationToken)
    {
        try
        {
            RecognitionConfirmationResult result = await confirmation.ExecuteAsync(submission, cancellationToken);
            if (result.Errors is not null)
            {
                return Ok(new { result.Errors });
            }

            return result.Saved ? Ok(new { id = submission.Id }) : Conflict(ConfirmationConflict);
        }
        catch (HttpRequestException error) when (error.StatusCode.HasValue)
        {
            return CreateRecognitionErrorResponse(error);
        }
    }

    private async Task<IActionResult> CreateRecognitionResponseAsync(Task<byte[]> recognition)
    {
        try
        {
            byte[] result = await recognition;
            Response.Headers.CacheControl = "no-store";
            return File(result, MediaTypeNames.Application.Json);
        }
        catch (HttpRequestException error) when (error.StatusCode.HasValue)
        {
            return CreateRecognitionErrorResponse(error);
        }
    }

    private static ContentResult CreateRecognitionErrorResponse(HttpRequestException error)
    {
        return new() { StatusCode = (int?)error.StatusCode, ContentType = DocumentMediaTypes.Utf8PlainText, Content = error.Message };
    }
}