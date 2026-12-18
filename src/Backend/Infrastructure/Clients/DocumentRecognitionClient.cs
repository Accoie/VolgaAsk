using System.Net;
using System.Net.Http.Json;

using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class DocumentRecognitionClient(IHttpClientFactory clients) : IFieldValidator
{
    private const string RecognitionFailed = "Не удалось выполнить распознавание. Повторите попытку.";

    public async Task<CheckedFields> ValidateAsync(RecognitionFields input, CancellationToken cancellationToken)
    {
        var payload = new { template_id = input.TemplateId, input.Revision, input.Values };
        using JsonContent content = JsonContent.Create(payload, options: ServiceJson.Options);
        using HttpResponseMessage response = await SendAsync("validate", content, cancellationToken);
        return await response.Content.ReadFromJsonAsync<CheckedFields>(ServiceJson.Options, cancellationToken)
            ?? throw new InvalidDataException(RecognitionFailed);
    }

    public async Task<byte[]> ForwardAsync(string path, HttpContent content, CancellationToken cancellationToken)
    {
        using HttpResponseMessage response = await SendAsync(path, content, cancellationToken);
        return await response.Content.ReadAsByteArrayAsync(cancellationToken);
    }

    private async Task<HttpResponseMessage> SendAsync(string path, HttpContent content, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient("document-recognizer");
        HttpResponseMessage response = await client.PostAsync(path, content, cancellationToken);
        if (response.IsSuccessStatusCode)
        {
            return response;
        }

        using (response)
        {
            string message = RecognitionFailed;
            bool showDetails = response.StatusCode is HttpStatusCode.Conflict or HttpStatusCode.UnprocessableEntity;
            if (showDetails && response.Content.Headers.ContentType?.MediaType == "text/plain")
            {
                message = await response.Content.ReadAsStringAsync(cancellationToken);
            }

            throw new HttpRequestException(message, null, response.StatusCode);
        }
    }
}