using System.Net.Http.Headers;
using System.Text.Json;

using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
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
    internal const int MaxFieldsSizeBytes = 512 * 1024;
    private const string InvalidFileMessage = "Выберите файл JPEG, PNG, DOCX, PDF или TXT до 12 МБ.";
    private const string DocxMediaType = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

    private const int MaxUploadSizeBytes = 12 * 1024 * 1024;

    [HttpPost]
    [Consumes("image/jpeg", "image/png", DocxMediaType, "application/pdf", "text/plain")]
    [RequestSizeLimit(MaxUploadSizeBytes)]
    public async Task<IActionResult> RecognizeDocumentAsync(CancellationToken cancellationToken)
    {
        if (Request.ContentLength is 0 or > MaxUploadSizeBytes ||
            !MediaTypeHeaderValue.TryParse(Request.ContentType, out MediaTypeHeaderValue? contentType))
        {
            return BadRequest(InvalidFileMessage);
        }

        return await CreateRecognitionResponseAsync(recognizer.RecognizeDocumentAsync(Request.Body, contentType.ToString(), cancellationToken));
    }

    [HttpPost("extract")]
    [RequestSizeLimit(MaxFieldsSizeBytes)]
    public async Task<IActionResult> ExtractFieldsAsync(ExtractRecognitionFieldsRequest input, CancellationToken cancellationToken)
    {
        return await CreateRecognitionResponseAsync(recognizer.ExtractFieldsAsync(input, cancellationToken));
    }

    [HttpPost("validate")]
    [RequestSizeLimit(MaxFieldsSizeBytes)]
    public async Task<IActionResult> ValidateRecognitionAsync(RecognitionFieldsRequest input, CancellationToken cancellationToken)
    {
        return await CreateRecognitionResponseAsync(recognizer.ValidateRecognitionAsync(input, cancellationToken));
    }

    [HttpPut("{id:guid}/source")]
    [Consumes("multipart/form-data")]
    [RequestSizeLimit(MaxUploadSizeBytes + 1024 * 1024)]
    public async Task<IActionResult> ConfirmRecognitionWithSourceAsync(
        Guid id,
        [FromForm] ConfirmRecognitionUploadRequest upload,
        CancellationToken cancellationToken)
    {
        string filename = Path.GetFileName(upload.File.FileName);
        if (!IsValidSourceUpload(upload, filename))
        {
            return BadRequest(InvalidFileMessage);
        }

        RecognitionFieldsRequest? input = ParseRecognitionFields(upload.Fields);
        if (input is null || !TryValidateModel(input))
        {
            return BadRequest();
        }

        OriginalFile source = await ReadOriginalFileAsync(id, upload, filename, cancellationToken);
        return await SaveConfirmedRecognitionAsync(id, input, source, cancellationToken);
    }

    [HttpPut("{id:guid}")]
    [RequestSizeLimit(MaxFieldsSizeBytes)]
    public Task<IActionResult> ConfirmRecognitionAsync(Guid id, RecognitionFieldsRequest input, CancellationToken cancellationToken)
    {
        return SaveConfirmedRecognitionAsync(id, input, null, cancellationToken);
    }

    private static bool IsValidSourceUpload(ConfirmRecognitionUploadRequest upload, string filename)
    {
        IFormFile file = upload.File;
        string? transcript = upload.Transcript;
        if (file.Length is 0 or > MaxUploadSizeBytes ||
            file.ContentType is not ("image/jpeg" or "image/png" or DocxMediaType or "application/pdf" or "text/plain"))
        {
            return false;
        }

        bool hasInvalidFileName = string.IsNullOrWhiteSpace(filename) || filename.Length > 255 || filename.Any(char.IsControl);
        return !hasInvalidFileName && transcript?.Contains('\0') != true;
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

    private static async Task<OriginalFile> ReadOriginalFileAsync(
        Guid id,
        ConfirmRecognitionUploadRequest upload,
        string filename,
        CancellationToken cancellationToken)
    {
        IFormFile file = upload.File;
        byte[] content = new byte[file.Length];
        await using Stream stream = file.OpenReadStream();
        await stream.ReadExactlyAsync(content, cancellationToken);
        return new OriginalFile
        {
            Id = id,
            Filename = filename,
            ContentType = file.ContentType,
            Content = content,
            Transcript = upload.Transcript ?? "",
        };
    }

    private async Task<IActionResult> SaveConfirmedRecognitionAsync(
        Guid id,
        RecognitionFieldsRequest input,
        OriginalFile? source,
        CancellationToken cancellationToken)
    {
        try
        {
            RecognitionFields fields = new(input.TemplateId, input.Revision, input.Values);
            RecognitionSubmission submission = new(User.GetAccountId(), id, fields, source);
            RecognitionConfirmationResult result = await confirmation.ExecuteAsync(submission, cancellationToken);
            if (result.Errors is not null)
            {
                return Ok(new { result.Errors });
            }

            return result.Saved ? Ok(new { id }) : Conflict("Эта запись уже сохранена с другими значениями.");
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
            return File(result, "application/json");
        }
        catch (HttpRequestException error) when (error.StatusCode.HasValue)
        {
            return CreateRecognitionErrorResponse(error);
        }
    }

    private static ContentResult CreateRecognitionErrorResponse(HttpRequestException error)
    {
        return new() { StatusCode = (int?)error.StatusCode, ContentType = "text/plain; charset=utf-8", Content = error.Message };
    }
}