using System.ComponentModel.DataAnnotations;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace VolgaAsk;

public enum FieldType { String, Date, Integer, Choice }
public sealed record TemplateComponent([Required, MaxLength(160)] string Label, bool Required = true,
    [MaxLength(500)] string? Question = null, FieldType? Type = null, string[]? Options = null,
    ComponentBounds? Constraints = null,
    [property: JsonPropertyName("profile_key"), JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    [MaxLength(100)] string? ProfileKey = null);
public sealed record ParagraphEdit(int Paragraph, int Start, int End, string? Component, string Text = "",
    bool DeleteParagraph = false);
public sealed record ComponentBounds(int? Min, int? Max, string? Pattern);
public sealed record TemplateFieldSettings(string Key, string Label, bool Required, string? Question,
    FieldType? Type = null, string[]? Options = null, ComponentBounds? Constraints = null,
    [property: JsonPropertyName("profile_key"), JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    [MaxLength(100)] string? ProfileKey = null);
public sealed record TemplateChanges([Required, MaxLength(500)] string Title, int Revision,
    [Required, MaxLength(2000)] List<ParagraphEdit> Edits,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] List<TemplateFieldSettings>? Fields = null);

[ApiController, Route("api/templates"), Authorize(Roles = "Admin,Employee")]
public sealed class TemplatesController(IHttpClientFactory clients) : ControllerBase
{
    private const string InvalidFormUpload = "Укажите название и выберите DOCX или PDF до 12 МБ.";
    private const string CatalogRequestFailed = "Не удалось обработать запрос к каталогу шаблонов.";

    private const int UploadLimit = 12 * 1024 * 1024;

    [HttpGet]
    public Task<IActionResult> Library(CancellationToken ct) => Forward("templates", ct);

    [HttpGet("catalog")]
    public Task<IActionResult> Catalog(CancellationToken ct) => Forward("templates/catalog", ct);

    [HttpPost("upload"), Consumes("multipart/form-data"), RequestSizeLimit(UploadLimit + 65536)]
    public async Task<IActionResult> Upload(IFormFile file, [FromForm, MaxLength(500)] string title, CancellationToken ct)
    {
        var filename = Path.GetFileName(file.FileName.Replace('\\', '/'));
        if (string.IsNullOrWhiteSpace(title) || filename.Length > 255 || file.Length == 0 || file.Length > UploadLimit ||
            !new[] { ".docx", ".pdf" }.Contains(Path.GetExtension(filename), StringComparer.OrdinalIgnoreCase))
            return BadRequest(InvalidFormUpload);
        using var content = new StreamContent(file.OpenReadStream());
        var path = $"templates/upload?title={Uri.EscapeDataString(title.Trim())}&filename={Uri.EscapeDataString(filename)}";
        return await Forward(path, ct, HttpMethod.Post, content);
    }

    [HttpDelete("{id:regex(^[[a-z0-9_]]+$)}")]
    public Task<IActionResult> Delete(string id, CancellationToken ct) =>
        Forward($"templates/{id}", ct, HttpMethod.Delete);

    [HttpPost("catalog/{source:regex(^[[0-9a-f]]+$)}/import")]
    public Task<IActionResult> Import(string source, CancellationToken ct) =>
        Forward($"templates/catalog/{source}/import", ct, HttpMethod.Post);

    [HttpPost("components")]
    public Task<IActionResult> CreateComponent(TemplateComponent component, CancellationToken ct) =>
        Forward("templates/components", ct, HttpMethod.Post, component);

    [HttpPut("components/{key:regex(^[[a-z0-9_]]+$)}")]
    public Task<IActionResult> UpdateComponent(string key, TemplateComponent component, CancellationToken ct) =>
        Forward($"templates/components/{key}", ct, HttpMethod.Put, component);

    [HttpDelete("components/{key:regex(^[[a-z0-9_]]+$)}")]
    public Task<IActionResult> DeleteComponent(string key, CancellationToken ct) =>
        Forward($"templates/components/{key}", ct, HttpMethod.Delete);

    [HttpGet("{id:regex(^[[a-z0-9_]]+$)}/editor")]
    public Task<IActionResult> Editor(string id, CancellationToken ct) => Forward($"templates/{id}/editor", ct);

    [HttpGet("{id:regex(^[[a-z0-9_]]+$)}/source")]
    public Task<IActionResult> Source(string id, CancellationToken ct) => Forward($"templates/{id}/source", ct);

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/preview")]
    public Task<IActionResult> Preview(string id, TemplateChanges changes, CancellationToken ct) =>
        Forward($"templates/{id}/preview", ct, HttpMethod.Post, changes);

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/layout")]
    public Task<IActionResult> Layout(string id, TemplateChanges changes, CancellationToken ct) =>
        Forward($"templates/{id}/layout", ct, HttpMethod.Post, changes);

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/publish")]
    public Task<IActionResult> Publish(string id, TemplateChanges changes, CancellationToken ct) =>
        Forward($"templates/{id}/publish", ct, HttpMethod.Post, changes);

    private async Task<IActionResult> Forward(string path, CancellationToken ct, HttpMethod? method = null,
        object? body = null)
    {
        using var client = clients.CreateClient("template-management");
        using var request = new HttpRequestMessage(method ?? HttpMethod.Get, path);
        if (body is not null) request.Content = body as HttpContent ?? JsonContent.Create(body, options: Documents.JsonOptions);
        using var response = await client.SendAsync(request, ct);
        if (!response.IsSuccessStatusCode)
        {
            var message = CatalogRequestFailed;
            if (response.Content.Headers.ContentType?.MediaType == "application/json")
            {
                using var json = JsonDocument.Parse(await response.Content.ReadAsStreamAsync(ct));
                if (json.RootElement.TryGetProperty("detail", out var detail) && detail.ValueKind == JsonValueKind.String)
                    message = detail.GetString()!;
            }
            return new ContentResult { StatusCode = (int)response.StatusCode, ContentType = "text/plain; charset=utf-8",
                Content = message };
        }
        if (response.StatusCode == System.Net.HttpStatusCode.NoContent) return NoContent();
        Response.StatusCode = (int)response.StatusCode;
        return File(await response.Content.ReadAsByteArrayAsync(ct),
            response.Content.Headers.ContentType?.MediaType ?? "application/json");
    }
}
