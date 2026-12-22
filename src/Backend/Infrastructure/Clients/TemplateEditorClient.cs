using System.Net.Http.Json;

using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class TemplateEditorClient(TemplateManagementClient catalog) : ITemplateEditor
{
    public Task<TemplateResponse> GetLibraryAsync(CancellationToken cancellationToken)
    {
        return catalog.SendAsync("templates", cancellationToken);
    }

    public Task<TemplateResponse> GetCatalogAsync(CancellationToken cancellationToken)
    {
        return catalog.SendAsync("templates/catalog", cancellationToken);
    }

    public async Task<TemplateResponse> UploadAsync(Stream stream, string filename, string title, CancellationToken cancellationToken)
    {
        using StreamContent content = new(stream);
        string path = $"templates/upload?title={Uri.EscapeDataString(title)}&filename={Uri.EscapeDataString(filename)}";
        return await catalog.SendAsync(path, cancellationToken, HttpMethod.Post, content);
    }

    public Task<TemplateResponse> DeleteAsync(string id, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/{id}", cancellationToken, HttpMethod.Delete);
    }

    public Task<TemplateResponse> ImportAsync(string source, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/catalog/{source}/import", cancellationToken, HttpMethod.Post);
    }

    public Task<TemplateResponse> CreateComponentAsync(TemplateComponent component, CancellationToken cancellationToken)
    {
        return catalog.SendAsync("templates/components", cancellationToken, HttpMethod.Post, JsonContent.Create(component, options: ServiceJson.Options));
    }

    public Task<TemplateResponse> UpdateComponentAsync(string key, TemplateComponent component, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/components/{key}", cancellationToken, HttpMethod.Put, JsonContent.Create(component, options: ServiceJson.Options));
    }

    public Task<TemplateResponse> DeleteComponentAsync(string key, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/components/{key}", cancellationToken, HttpMethod.Delete);
    }

    public Task<TemplateResponse> GetEditorAsync(string id, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/{id}/editor", cancellationToken);
    }

    public Task<TemplateResponse> GetSourceAsync(string id, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/{id}/source", cancellationToken);
    }

    public Task<TemplateResponse> PreviewAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/{id}/preview", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: ServiceJson.Options));
    }

    public Task<TemplateResponse> GetLayoutAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/{id}/layout", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: ServiceJson.Options));
    }

    public Task<TemplateResponse> PublishAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return catalog.SendAsync($"templates/{id}/publish", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: ServiceJson.Options));
    }
}