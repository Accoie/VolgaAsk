using System.Net.Http.Json;
using System.Text.Json;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class TemplateManagementClient(IHttpClientFactory clients) : IFieldCatalog, IPublishedTemplates
{
    private const string CatalogRequestFailed = "Не удалось обработать запрос к каталогу шаблонов.";

    public async Task<List<string>> GetTitlesAsync(int limit, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient("template-management");
        List<PublishedTitle>? templates = await client.GetFromJsonAsync<List<PublishedTitle>>("templates/published", cancellationToken);
        return (templates ?? []).Select(template => template.Title)
            .Where(title => !string.IsNullOrWhiteSpace(title))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .Take(limit)
            .ToList();
    }

    public async Task<List<ArchivedField>> GetFieldsAsync(TemplateVersion[] versions, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient("template-management");
        using HttpResponseMessage response = await client.PostAsJsonAsync("templates/archive/fields", versions, cancellationToken);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<List<ArchivedField>>(cancellationToken: cancellationToken)
            ?? throw new InvalidDataException("Каталог не вернул определения полей.");
    }

    public async Task<TemplateResponse> SendAsync(string path, CancellationToken cancellationToken, HttpMethod? method = null, HttpContent? body = null)
    {
        using HttpClient client = clients.CreateClient("template-management");
        using HttpRequestMessage request = new(method ?? HttpMethod.Get, path) { Content = body };
        using HttpResponseMessage response = await client.SendAsync(request, cancellationToken);
        int status = (int)response.StatusCode;
        if (!response.IsSuccessStatusCode)
        {
            return new(status, "text/plain; charset=utf-8", [], await ReadCatalogErrorAsync(response.Content, cancellationToken));
        }

        string media = response.Content.Headers.ContentType?.MediaType ?? "application/json";
        return new(status, media, await response.Content.ReadAsByteArrayAsync(cancellationToken));
    }

    private static async Task<string> ReadCatalogErrorAsync(HttpContent content, CancellationToken cancellationToken)
    {
        if (content.Headers.ContentType?.MediaType != "application/json")
        {
            return CatalogRequestFailed;
        }

        using JsonDocument json = await JsonDocument.ParseAsync(await content.ReadAsStreamAsync(cancellationToken), cancellationToken: cancellationToken);
        return json.RootElement.TryGetProperty("detail", out JsonElement detail) && detail.ValueKind == JsonValueKind.String
            ? detail.GetString() ?? CatalogRequestFailed
            : CatalogRequestFailed;
    }

    private sealed record PublishedTitle(string Title);
}