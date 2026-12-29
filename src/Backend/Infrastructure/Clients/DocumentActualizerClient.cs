using System.Net;
using System.Net.Http.Json;

using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class DocumentActualizerClient(IHttpClientFactory clients) : IDocumentActualizerClient
{
    private readonly HttpClient _client = clients.CreateClient(CoreHttpClientNames.DocumentActualizer);

    public async Task RefreshCatalogAsync(CancellationToken cancellationToken)
    {
        using HttpResponseMessage response = await _client.PostAsync("catalog/refresh", null, cancellationToken);
        response.EnsureSuccessStatusCode();
    }

    public Task<Stream> OpenPreviewAsync(Guid catalogDocumentId, CancellationToken cancellationToken)
    {
        return _client.GetStreamAsync($"documents/{catalogDocumentId}/preview", cancellationToken);
    }

    public async Task<string?> ImportAsync(Guid catalogDocumentId, Guid documentId, string? checksum, CancellationToken cancellationToken)
    {
        string path = $"documents/{catalogDocumentId}/imports/{documentId}";
        if (checksum != null)
        {
            path += $"?checksum={Uri.EscapeDataString(checksum)}";
        }

        using HttpResponseMessage response = await _client.PostAsync(path, null, cancellationToken);
        if (response.StatusCode == HttpStatusCode.Conflict && checksum != null)
        {
            throw new PortalVersionChangedException();
        }

        if (response.StatusCode is HttpStatusCode.Conflict or HttpStatusCode.NotFound)
        {
            return null;
        }

        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<string>(cancellationToken);
    }
}