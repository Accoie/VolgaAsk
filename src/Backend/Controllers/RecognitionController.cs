using System.ComponentModel.DataAnnotations;
using System.Net;
using System.Net.Http.Headers;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed record ExtractionInput([property: JsonPropertyName("template_id")] [Required] string TemplateId,
    [Range(1, int.MaxValue)] int Revision, [MaxLength(60000)] string? Text);
public sealed record RecognitionFields([property: JsonPropertyName("template_id")] [Required] string TemplateId,
    [Range(1, int.MaxValue)] int Revision, [Required] Dictionary<string, JsonElement> Values);
public sealed record CheckedFields(JsonElement Values, Dictionary<string, string> Errors);

[ApiController, Route("api/recognition"), Authorize(Roles = "Admin,Employee")]
public sealed class RecognitionController(IHttpClientFactory clients, AppDb db) : ControllerBase
{
    private const string InvalidFile = "Выберите файл JPEG, PNG, DOCX, PDF или TXT до 12 МБ.";
    private const string Docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
    private const string RecognitionFailed = "Не удалось выполнить распознавание. Повторите попытку.";
    private const string ApplicationAlreadySaved = "Эта запись уже сохранена с другими значениями.";

    private const int FileLimit = 12 * 1024 * 1024;

    [HttpPost, Consumes("image/jpeg", "image/png", Docx, "application/pdf", "text/plain"), RequestSizeLimit(FileLimit)]
    public async Task<IActionResult> Recognize(CancellationToken ct)
    {
        if (Request.ContentLength is 0 or > FileLimit)
            return BadRequest(InvalidFile);
        using var content = new StreamContent(Request.Body);
        content.Headers.ContentType = MediaTypeHeaderValue.Parse(Request.ContentType!);
        return await Forward("recognize", content, ct);
    }

    [HttpPost("extract"), RequestSizeLimit(512 * 1024)]
    public async Task<IActionResult> Extract(ExtractionInput input, CancellationToken ct)
    {
        using var content = JsonContent.Create(input with { Text = input.Text ?? "" });
        return await Forward("extract", content, ct);
    }

    [HttpPost("validate"), RequestSizeLimit(512 * 1024)]
    public async Task<IActionResult> Validate(RecognitionFields input, CancellationToken ct)
    {
        using var content = JsonContent.Create(input);
        return await Forward("validate", content, ct);
    }

    [HttpPut("{id:guid}/source"), Consumes("multipart/form-data"), RequestSizeLimit(FileLimit + 1024 * 1024)]
    public async Task<IActionResult> ConfirmWithSource(Guid id, [FromForm] IFormFile file,
        [FromForm, MaxLength(512 * 1024)] string fields, [FromForm, MaxLength(60000)] string? transcript, CancellationToken ct)
    {
        if (file.Length is 0 or > FileLimit ||
            file.ContentType is not ("image/jpeg" or "image/png" or Docx or "application/pdf" or "text/plain"))
            return BadRequest(InvalidFile);

        var filename = Path.GetFileName(file.FileName);
        if (string.IsNullOrWhiteSpace(filename) || filename.Length > 255 || filename.Any(char.IsControl) ||
            transcript?.Contains('\0') == true) return BadRequest(InvalidFile);
        RecognitionFields? input;
        try
        {
            input = JsonSerializer.Deserialize<RecognitionFields>(fields, new JsonSerializerOptions(JsonSerializerDefaults.Web));
        }
        catch (JsonException) { return BadRequest(); }
        if (input is null || !TryValidateModel(input)) return BadRequest();

        var content = new byte[file.Length];
        await using var stream = file.OpenReadStream();
        await stream.ReadExactlyAsync(content, ct);
        var source = new ApplicationSource {
            Id = id, Filename = filename, ContentType = file.ContentType, Content = content, Transcript = transcript ?? ""
        };
        return await Save(id, input, source, ct);
    }

    [HttpPut("{id:guid}"), RequestSizeLimit(512 * 1024)]
    public Task<IActionResult> Confirm(Guid id, RecognitionFields input, CancellationToken ct) =>
        Save(id, input, null, ct);

    private async Task<IActionResult> Save(Guid id, RecognitionFields input, ApplicationSource? source, CancellationToken ct)
    {
        using var client = clients.CreateClient("document-recognizer");
        using var response = await client.PostAsJsonAsync("validate", input, ct);
        if (!response.IsSuccessStatusCode) return await ServiceError(response, ct);
        var checkedFields = await response.Content.ReadFromJsonAsync<CheckedFields>(cancellationToken: ct);
        if (checkedFields is null) return StatusCode(502);
        if (checkedFields.Errors.Count > 0) return Ok(new { errors = checkedFields.Errors });

        var document = new RecognizedDocument {
            Id = id, TemplateId = input.TemplateId, Revision = input.Revision,
            Values = checkedFields.Values.GetRawText(), CreatedBy = User.AccountId(), Source = source
        };
        db.RecognizedDocuments.Add(document);
        try
        {
            await db.SaveChangesAsync(ct);
        }
        catch (DbUpdateException error) when (error.InnerException is Npgsql.PostgresException { SqlState: "23505" })
        {
            var existing = db.RecognizedDocuments.AsNoTracking().Where(row =>
                row.Id == id && row.CreatedBy == document.CreatedBy && row.TemplateId == document.TemplateId &&
                row.Revision == document.Revision && row.Values == document.Values);
            var alreadySaved = source is null
                ? await existing.AnyAsync(row => row.Source == null, ct)
                : await existing.AnyAsync(row => row.Source != null && row.Source.Content == source.Content &&
                    row.Source.Filename == source.Filename && row.Source.ContentType == source.ContentType &&
                    row.Source.Transcript == source.Transcript, ct);
            if (!alreadySaved) return Conflict(ApplicationAlreadySaved);
        }
        return Ok(new { id });
    }

    private async Task<IActionResult> Forward(string path, HttpContent content, CancellationToken ct)
    {
        using var client = clients.CreateClient("document-recognizer");
        using var response = await client.PostAsync(path, content, ct);
        if (!response.IsSuccessStatusCode) return await ServiceError(response, ct);
        Response.Headers.CacheControl = "no-store";
        return File(await response.Content.ReadAsByteArrayAsync(ct), "application/json");
    }

    private static async Task<IActionResult> ServiceError(HttpResponseMessage response, CancellationToken ct)
    {
        var message = RecognitionFailed;
        if (response.Content.Headers.ContentType?.MediaType == "text/plain" &&
            response.StatusCode is HttpStatusCode.Conflict or HttpStatusCode.UnprocessableEntity)
            message = await response.Content.ReadAsStringAsync(ct);
        return new ContentResult { StatusCode = (int)response.StatusCode, ContentType = "text/plain; charset=utf-8", Content = message };
    }
}
