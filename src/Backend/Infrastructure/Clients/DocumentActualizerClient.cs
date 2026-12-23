using System.Net;

using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class DocumentActualizerClient(IHttpClientFactory clients) : IDocumentActualizerClient
{
    private readonly HttpClient _client = clients.CreateClient("document-actualizer");

    public Task<Stream> OpenPreviewAsync(Guid catalogId, CancellationToken cancellationToken)
    {
        return _client.GetStreamAsync($"documents/{catalogId}/preview", cancellationToken);
    }

    public async Task<bool> ImportAsync(Guid catalogId, Guid documentId, string checksum, CancellationToken cancellationToken)
    {
        string path = $"documents/{catalogId}/imports/{documentId}?checksum={Uri.EscapeDataString(checksum)}";
        using HttpResponseMessage response = await _client.PostAsync(path, null, cancellationToken);
        if (response.StatusCode is HttpStatusCode.Conflict or HttpStatusCode.NotFound)
        {
            return false;
        }

        response.EnsureSuccessStatusCode();
        return true;
    }
}