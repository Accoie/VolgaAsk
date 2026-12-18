using System.ComponentModel.DataAnnotations;

using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Infrastructure.Clients;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk;

[ApiController]
[Route("api/templates")]
[Authorize(Roles = Auth.StaffRoles)]
public sealed class TemplatesController(TemplateManagementClient client) : ControllerBase
{
    private const int UploadLimit = 12 * 1024 * 1024;

    [HttpGet]
    public Task<IActionResult> GetLibraryAsync(CancellationToken cancellationToken)
    {
        return ForwardAsync("templates", cancellationToken);
    }

    [HttpGet("catalog")]
    public Task<IActionResult> GetCatalogAsync(CancellationToken cancellationToken)
    {
        return ForwardAsync("templates/catalog", cancellationToken);
    }

    [HttpPost("upload")]
    [Consumes("multipart/form-data")]
    [RequestSizeLimit(UploadLimit + 65536)]
    public async Task<IActionResult> UploadAsync(IFormFile file, [FromForm, MaxLength(500)] string title, CancellationToken cancellationToken)
    {
        string filename = Path.GetFileName(file.FileName.Replace('\\', '/'));
        string extension = Path.GetExtension(filename);
        bool supported = extension.Equals(".docx", StringComparison.OrdinalIgnoreCase) || extension.Equals(".pdf", StringComparison.OrdinalIgnoreCase);
        bool validName = !string.IsNullOrWhiteSpace(title) && filename.Length <= 255;
        if (!validName || !supported || file.Length is 0 or > UploadLimit)
        {
            return BadRequest("Укажите название и выберите DOCX или PDF до 12 МБ.");
        }

        using StreamContent content = new StreamContent(file.OpenReadStream());
        string path = $"templates/upload?title={Uri.EscapeDataString(title.Trim())}&filename={Uri.EscapeDataString(filename)}";
        return await ForwardAsync(path, cancellationToken, HttpMethod.Post, content);
    }

    [HttpDelete("{id:regex(^[[a-z0-9_]]+$)}")]
    public Task<IActionResult> DeleteAsync(string id, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/{id}", cancellationToken, HttpMethod.Delete);
    }

    [HttpPost("catalog/{source:regex(^[[0-9a-f]]+$)}/import")]
    public Task<IActionResult> ImportAsync(string source, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/catalog/{source}/import", cancellationToken, HttpMethod.Post);
    }

    [HttpPost("components")]
    public Task<IActionResult> CreateComponentAsync(TemplateComponent component, CancellationToken cancellationToken)
    {
        return ForwardAsync("templates/components", cancellationToken, HttpMethod.Post, JsonContent.Create(component, options: ServiceJson.Options));
    }

    [HttpPut("components/{key:regex(^[[a-z0-9_]]+$)}")]
    public Task<IActionResult> UpdateComponentAsync(string key, TemplateComponent component, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/components/{key}", cancellationToken, HttpMethod.Put, JsonContent.Create(component, options: ServiceJson.Options));
    }

    [HttpDelete("components/{key:regex(^[[a-z0-9_]]+$)}")]
    public Task<IActionResult> DeleteComponentAsync(string key, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/components/{key}", cancellationToken, HttpMethod.Delete);
    }

    [HttpGet("{id:regex(^[[a-z0-9_]]+$)}/editor")]
    public Task<IActionResult> GetEditorAsync(string id, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/{id}/editor", cancellationToken);
    }

    [HttpGet("{id:regex(^[[a-z0-9_]]+$)}/source")]
    public Task<IActionResult> GetSourceAsync(string id, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/{id}/source", cancellationToken);
    }

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/preview")]
    public Task<IActionResult> PreviewAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/{id}/preview", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: ServiceJson.Options));
    }

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/layout")]
    public Task<IActionResult> GetLayoutAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/{id}/layout", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: ServiceJson.Options));
    }

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/publish")]
    public Task<IActionResult> PublishAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return ForwardAsync($"templates/{id}/publish", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: ServiceJson.Options));
    }

    private async Task<IActionResult> ForwardAsync(
        string path,
        CancellationToken cancellationToken,
        HttpMethod? method = null,
        HttpContent? body = null)
    {
        TemplateResponse result = await client.SendAsync(path, cancellationToken, method, body);
        if (result.Error != null)
        {
            return new ContentResult { StatusCode = result.Status, ContentType = result.MediaType, Content = result.Error };
        }

        Response.StatusCode = result.Status;
        return result.Status == StatusCodes.Status204NoContent ? NoContent() : File(result.Body, result.MediaType);
    }
}