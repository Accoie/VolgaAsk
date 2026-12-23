using System.Net.Mime;

using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Templates;
using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Application.UseCases.Templates;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Route("api/templates")]
[Authorize(Roles = SessionAuthentication.StaffRoles)]
public sealed class TemplatesController(ITemplateEditor editor) : ControllerBase
{
    private const string IdentifierPattern = "^[[a-z0-9_]]+$";
    private const string TemplateRoute = "{id:regex(" + IdentifierPattern + ")}";
    private const string ComponentRoute = "components/{key:regex(" + IdentifierPattern + ")}";
    private const string CatalogSourcePattern = "^[[0-9a-f]]+$";
    private const string ImportRoute = "catalog/{source:regex(" + CatalogSourcePattern + ")}/import";

    [HttpGet]
    public async Task<IActionResult> GetTemplateLibraryAsync(CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetTemplateLibraryAsync(cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpGet("catalog")]
    public async Task<IActionResult> GetTemplateCatalogAsync(CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetTemplateCatalogAsync(cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpPost("upload")]
    [Consumes(MediaTypeNames.Multipart.FormData)]
    [RequestSizeLimit(DocumentUploadRules.MaxTemplateBytes + UploadLimits.MultipartOverheadBytes)]
    public async Task<IActionResult> UploadTemplateAsync(
        [FromServices] RegisterTemplateUseCase registerTemplate,
        [FromForm] UploadTemplateRequest form,
        CancellationToken cancellationToken)
    {
        IFormFile file = form.File;
        using Stream stream = file.OpenReadStream();
        TemplateUpload upload = new(file.FileName, form.Title, file.Length, stream);
        TemplateResponse? result = await registerTemplate.ExecuteAsync(upload, cancellationToken);
        if (result is null)
        {
            return BadRequest(UploadErrors.InvalidTemplate);
        }

        return CreateTemplateResponse(result);
    }

    [HttpDelete(TemplateRoute)]
    public async Task<IActionResult> DeleteTemplateAsync(string id, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.DeleteTemplateAsync(id, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpPost(ImportRoute)]
    public async Task<IActionResult> ImportTemplateAsync(string source, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.ImportTemplateAsync(source, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpPost("components")]
    public async Task<IActionResult> CreateComponentAsync(TemplateComponent component, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.CreateComponentAsync(component, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpPut(ComponentRoute)]
    public async Task<IActionResult> UpdateComponentAsync(string key, TemplateComponent component, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.UpdateComponentAsync(key, component, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpDelete(ComponentRoute)]
    public async Task<IActionResult> DeleteComponentAsync(string key, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.DeleteComponentAsync(key, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpGet(TemplateRoute + "/editor")]
    public async Task<IActionResult> GetTemplateEditorAsync(string id, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetTemplateEditorAsync(id, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpGet(TemplateRoute + "/source")]
    public async Task<IActionResult> GetTemplateSourceAsync(string id, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetTemplateSourceAsync(id, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpPost(TemplateRoute + "/preview")]
    public async Task<IActionResult> PreviewTemplateAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.PreviewTemplateAsync(id, changes, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpPost(TemplateRoute + "/layout")]
    public async Task<IActionResult> GetTemplateLayoutAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.GetTemplateLayoutAsync(id, changes, cancellationToken);
        return CreateTemplateResponse(result);
    }

    [HttpPost(TemplateRoute + "/publish")]
    public async Task<IActionResult> PublishTemplateAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        TemplateResponse result = await editor.PublishTemplateAsync(id, changes, cancellationToken);
        return CreateTemplateResponse(result);
    }

    private IActionResult CreateTemplateResponse(TemplateResponse result)
    {
        if (result.Error != null)
        {
            return new ContentResult { StatusCode = result.Status, ContentType = result.MediaType, Content = result.Error };
        }

        Response.StatusCode = result.Status;
        return result.Status == StatusCodes.Status204NoContent ? NoContent() : File(result.Body, result.MediaType);
    }
}