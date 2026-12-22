using System.ComponentModel.DataAnnotations;

using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

namespace VolgaAsk;

[ApiController]
[Route("api/templates")]
[Authorize(Roles = Auth.StaffRoles)]
public sealed class TemplatesController(ITemplateEditor editor) : ControllerBase
{
    private const int UploadLimit = 12 * 1024 * 1024;

    [HttpGet]
    public async Task<IActionResult> GetLibraryAsync(CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetLibraryAsync(cancellationToken);
        return Present(result);
    }

    [HttpGet("catalog")]
    public async Task<IActionResult> GetCatalogAsync(CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetCatalogAsync(cancellationToken);
        return Present(result);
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

        using Stream stream = file.OpenReadStream();
        TemplateResponse result = await editor.UploadAsync(stream, filename, title.Trim(), cancellationToken);
        return Present(result);
    }

    [HttpDelete("{id:regex(^[[a-z0-9_]]+$)}")]
    public async Task<IActionResult> DeleteAsync(string id, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.DeleteAsync(id, cancellationToken);
        return Present(result);
    }

    [HttpPost("catalog/{source:regex(^[[0-9a-f]]+$)}/import")]
    public async Task<IActionResult> ImportAsync(string source, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.ImportAsync(source, cancellationToken);
        return Present(result);
    }

    [HttpPost("components")]
    public async Task<IActionResult> CreateComponentAsync(TemplateComponent component, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.CreateComponentAsync(component, cancellationToken);
        return Present(result);
    }

    [HttpPut("components/{key:regex(^[[a-z0-9_]]+$)}")]
    public async Task<IActionResult> UpdateComponentAsync(string key, TemplateComponent component, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.UpdateComponentAsync(key, component, cancellationToken);
        return Present(result);
    }

    [HttpDelete("components/{key:regex(^[[a-z0-9_]]+$)}")]
    public async Task<IActionResult> DeleteComponentAsync(string key, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.DeleteComponentAsync(key, cancellationToken);
        return Present(result);
    }

    [HttpGet("{id:regex(^[[a-z0-9_]]+$)}/editor")]
    public async Task<IActionResult> GetEditorAsync(string id, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetEditorAsync(id, cancellationToken);
        return Present(result);
    }

    [HttpGet("{id:regex(^[[a-z0-9_]]+$)}/source")]
    public async Task<IActionResult> GetSourceAsync(string id, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetSourceAsync(id, cancellationToken);
        return Present(result);
    }

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/preview")]
    public async Task<IActionResult> PreviewAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.PreviewAsync(id, changes, cancellationToken);
        return Present(result);
    }

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/layout")]
    public async Task<IActionResult> GetLayoutAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetLayoutAsync(id, changes, cancellationToken);
        return Present(result);
    }

    [HttpPost("{id:regex(^[[a-z0-9_]]+$)}/publish")]
    public async Task<IActionResult> PublishAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.PublishAsync(id, changes, cancellationToken);
        return Present(result);
    }

    private IActionResult Present(TemplateResponse result)
    {
        if (result.Error != null)
        {
            return new ContentResult { StatusCode = result.Status, ContentType = result.MediaType, Content = result.Error };
        }

        Response.StatusCode = result.Status;
        return result.Status == StatusCodes.Status204NoContent ? NoContent() : File(result.Body, result.MediaType);
    }
}