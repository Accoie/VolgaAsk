using System.Net.Http.Json;
using System.Net.Mime;
using System.Text.Json;

using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Templates;
using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class TemplateEditor(IHttpClientFactory clients) : ITemplateEditor
{
    private const string CatalogRequestFailed = "Не удалось обработать запрос к каталогу шаблонов.";

    public Task<TemplateResponse> GetTemplateLibraryAsync(CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync("templates", cancellationToken);
    }

    public Task<TemplateResponse> GetTemplateCatalogAsync(CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync("templates/catalog", cancellationToken);
    }

    public async Task<TemplateResponse> UploadTemplateAsync(TemplateUpload upload, CancellationToken cancellationToken)
    {
        using StreamContent content = new(upload.Content);
        string path = $"templates/upload?title={Uri.EscapeDataString(upload.Title)}&filename={Uri.EscapeDataString(upload.Filename)}";
        return await SendEditorRequestAsync(path, cancellationToken, HttpMethod.Post, content);
    }

    public Task<TemplateResponse> DeleteTemplateAsync(string id, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/{id}", cancellationToken, HttpMethod.Delete);
    }

    public Task<TemplateResponse> ImportTemplateAsync(string source, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/catalog/{source}/import", cancellationToken, HttpMethod.Post);
    }

    public Task<TemplateResponse> CreateComponentAsync(TemplateComponent component, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync("templates/components", cancellationToken, HttpMethod.Post, JsonContent.Create(component, options: CoreServiceJson.Options));
    }

    public Task<TemplateResponse> UpdateComponentAsync(string key, TemplateComponent component, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/components/{key}", cancellationToken, HttpMethod.Put, JsonContent.Create(component, options: CoreServiceJson.Options));
    }

    public Task<TemplateResponse> DeleteComponentAsync(string key, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/components/{key}", cancellationToken, HttpMethod.Delete);
    }

    public Task<TemplateResponse> GetTemplateEditorAsync(string id, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/{id}/editor", cancellationToken);
    }

    public Task<TemplateResponse> GetTemplateSourceAsync(string id, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/{id}/source", cancellationToken);
    }

    public Task<TemplateResponse> PreviewTemplateAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/{id}/preview", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: CoreServiceJson.Options));
    }

    public Task<TemplateResponse> GetTemplateLayoutAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/{id}/layout", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: CoreServiceJson.Options));
    }

    public Task<TemplateResponse> PublishTemplateAsync(string id, TemplateChanges changes, CancellationToken cancellationToken)
    {
        return SendEditorRequestAsync($"templates/{id}/publish", cancellationToken, HttpMethod.Post, JsonContent.Create(changes, options: CoreServiceJson.Options));
    }

    private async Task<TemplateResponse> SendEditorRequestAsync(
        string path,
        CancellationToken cancellationToken,
        HttpMethod? method = null,
        HttpContent? body = null)
    {
        using HttpClient client = clients.CreateClient(CoreHttpClientNames.TemplateManagement);
        using HttpRequestMessage request = new(method ?? HttpMethod.Get, path) { Content = body };
        using HttpResponseMessage response = await client.SendAsync(request, cancellationToken);
        int status = (int)response.StatusCode;
        if (!response.IsSuccessStatusCode)
        {
            return new(status, DocumentMediaTypes.Utf8PlainText, [], await ReadCatalogErrorAsync(response.Content, cancellationToken));
        }

        string media = response.Content.Headers.ContentType?.MediaType ?? MediaTypeNames.Application.Json;
        return new(status, media, await response.Content.ReadAsByteArrayAsync(cancellationToken));
    }

    private static async Task<string> ReadCatalogErrorAsync(HttpContent content, CancellationToken cancellationToken)
    {
        if (content.Headers.ContentType?.MediaType != MediaTypeNames.Application.Json)
        {
            return CatalogRequestFailed;
        }

        using JsonDocument json = await JsonDocument.ParseAsync(await content.ReadAsStreamAsync(cancellationToken), cancellationToken: cancellationToken);
        return json.RootElement.TryGetProperty("detail", out JsonElement detail) && detail.ValueKind == JsonValueKind.String
            ? detail.GetString() ?? CatalogRequestFailed
            : CatalogRequestFailed;
    }
}