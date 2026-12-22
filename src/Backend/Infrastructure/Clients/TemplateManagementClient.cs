using System.Net.Http.Json;
using System.Text.Json;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class TemplateManagementClient(IHttpClientFactory clients, IConfiguration config, ILogger<TemplateManagementClient> logger) : IFieldCatalog, IPublishedTemplates
{
    private const string CatalogRequestFailed = "Не удалось обработать запрос к каталогу шаблонов.";

    public async Task<List<string>> GetTitlesAsync(int limit, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient("template-management");
        try
        {
            string path = $"templates/published/titles?limit={limit}";
            return await client.GetFromJsonAsync<List<string>>(path, cancellationToken) ?? [];
        }
        catch (Exception error) when (!cancellationToken.IsCancellationRequested && error is HttpRequestException or JsonException or OperationCanceledException)
        {
            logger.LogWarning(error, "Недоступны подсказки шаблонов");
            return [];
        }
    }

    public async Task<List<ArchivedField>> GetFieldsAsync(TemplateVersion[] versions, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient("template-management");
        using HttpResponseMessage response = await client.PostAsJsonAsync("templates/archive/fields", versions, cancellationToken);
        response.EnsureSuccessStatusCode();
        string nameSource = config["University:ApplicantNameSource"] ?? throw new InvalidOperationException("Set University:ApplicantNameSource.");
        List<CatalogField> fields = await response.Content.ReadFromJsonAsync<List<CatalogField>>(cancellationToken: cancellationToken)
            ?? throw new InvalidDataException("Каталог не вернул определения полей.");
        return fields.Select(field => new ArchivedField(
            field.TemplateId,
            field.Revision,
            field.Title,
            field.Key,
            field.Caption,
            field.ProfileKey == nameSource)).ToList();
    }

    internal async Task<TemplateResponse> SendAsync(string path, CancellationToken cancellationToken, HttpMethod? method = null, HttpContent? body = null)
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

    private sealed record CatalogField(string TemplateId, int Revision, string Title, string Key, string Caption, string? ProfileKey);
}