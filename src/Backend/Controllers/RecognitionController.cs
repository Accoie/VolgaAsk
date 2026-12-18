using System.Net.Http.Headers;
using System.Text.Json;

using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Infrastructure.Clients;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk;

[ApiController]
[Route("api/recognition")]
[Authorize(Roles = Auth.StaffRoles)]
public sealed class RecognitionController(DocumentRecognitionClient recognizer, ConfirmRecognition confirmation) : ControllerBase
{
    internal const int FieldsLimit = 512 * 1024;
    internal const int TranscriptLimit = 60000;
    private const string InvalidFile = "Выберите файл JPEG, PNG, DOCX, PDF или TXT до 12 МБ.";
    private const string Docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

    private const int FileLimit = 12 * 1024 * 1024;

    [HttpPost]
    [Consumes("image/jpeg", "image/png", Docx, "application/pdf", "text/plain")]
    [RequestSizeLimit(FileLimit)]
    public async Task<IActionResult> RecognizeAsync(CancellationToken cancellationToken)
    {
        if (Request.ContentLength is 0 or > FileLimit ||
            !MediaTypeHeaderValue.TryParse(Request.ContentType, out MediaTypeHeaderValue? contentType))
        {
            return BadRequest(InvalidFile);
        }

        using StreamContent content = new StreamContent(Request.Body);
        content.Headers.ContentType = contentType;
        return await ForwardAsync("recognize", content, cancellationToken);
    }

    [HttpPost("extract")]
    [RequestSizeLimit(FieldsLimit)]
    public async Task<IActionResult> ExtractAsync(ExtractionInput input, CancellationToken cancellationToken)
    {
        using JsonContent content = JsonContent.Create(input with { Text = input.Text ?? "" });
        return await ForwardAsync("extract", content, cancellationToken);
    }

    [HttpPost("validate")]
    [RequestSizeLimit(FieldsLimit)]
    public async Task<IActionResult> ValidateAsync(RecognitionInput input, CancellationToken cancellationToken)
    {
        using JsonContent content = JsonContent.Create(input, options: ServiceJson.Options);
        return await ForwardAsync("validate", content, cancellationToken);
    }

    [HttpPut("{id:guid}/source")]
    [Consumes("multipart/form-data")]
    [RequestSizeLimit(FileLimit + 1024 * 1024)]
    public async Task<IActionResult> ConfirmWithSourceAsync(Guid id, [FromForm] RecognitionUpload upload, CancellationToken cancellationToken)
    {
        string filename = Path.GetFileName(upload.File.FileName);
        if (!IsValidUpload(upload, filename))
        {
            return BadRequest(InvalidFile);
        }

        RecognitionInput? input = ParseFields(upload.Fields);
        if (input is null || !TryValidateModel(input))
        {
            return BadRequest();
        }

        OriginalFile source = await ReadSourceAsync(id, upload, filename, cancellationToken);
        return await SaveAsync(id, input, source, cancellationToken);
    }

    [HttpPut("{id:guid}")]
    [RequestSizeLimit(FieldsLimit)]
    public Task<IActionResult> ConfirmAsync(Guid id, RecognitionInput input, CancellationToken cancellationToken)
    {
        return SaveAsync(id, input, null, cancellationToken);
    }

    private static bool IsValidUpload(RecognitionUpload upload, string filename)
    {
        IFormFile file = upload.File;
        string? transcript = upload.Transcript;
        if (file.Length is 0 or > FileLimit ||
            file.ContentType is not ("image/jpeg" or "image/png" or Docx or "application/pdf" or "text/plain"))
        {
            return false;
        }

        bool invalidFilename = string.IsNullOrWhiteSpace(filename) || filename.Length > 255 || filename.Any(char.IsControl);
        return !invalidFilename && transcript?.Contains('\0') != true;
    }

    private static RecognitionInput? ParseFields(string fields)
    {
        try
        {
            return JsonSerializer.Deserialize<RecognitionInput>(fields, ServiceJson.Options);
        }
        catch (JsonException)
        {
            return null;
        }
    }

    private static async Task<OriginalFile> ReadSourceAsync(Guid id, RecognitionUpload upload, string filename, CancellationToken cancellationToken)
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

    private async Task<IActionResult> SaveAsync(Guid id, RecognitionInput input, OriginalFile? source, CancellationToken cancellationToken)
    {
        try
        {
            RecognitionFields fields = new(input.TemplateId, input.Revision, input.Values);
            RecognitionSubmission submission = new(User.GetAccountId(), id, fields, source);
            ConfirmationResult result = await confirmation.SaveAsync(submission, cancellationToken);
            if (result.Errors is not null)
            {
                return Ok(new { result.Errors });
            }

            return result.Saved ? Ok(new { id }) : Conflict("Эта запись уже сохранена с другими значениями.");
        }
        catch (HttpRequestException error) when (error.StatusCode.HasValue)
        {
            return CreateErrorResponse(error);
        }
    }

    private async Task<IActionResult> ForwardAsync(string path, HttpContent content, CancellationToken cancellationToken)
    {
        try
        {
            byte[] result = await recognizer.ForwardAsync(path, content, cancellationToken);
            Response.Headers.CacheControl = "no-store";
            return File(result, "application/json");
        }
        catch (HttpRequestException error) when (error.StatusCode.HasValue)
        {
            return CreateErrorResponse(error);
        }
    }

    private static ContentResult CreateErrorResponse(HttpRequestException error)
    {
        return new() { StatusCode = (int?)error.StatusCode, ContentType = "text/plain; charset=utf-8", Content = error.Message };
    }
}