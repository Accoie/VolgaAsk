using System.Net.Http.Json;
using System.Text.Json;

using VolgaAsk.Application.Ports.Templates;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class PublishedTemplateReader(
    IHttpClientFactory clients,
    ILogger<PublishedTemplateReader> logger) : IPublishedTemplateReader
{
    public async Task<List<string>> GetTemplateTitlesAsync(int limit, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient(CoreHttpClientNames.TemplateManagement);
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
}