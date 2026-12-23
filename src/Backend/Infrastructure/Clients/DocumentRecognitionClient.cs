using System.Net;
using System.Net.Http.Json;
using System.Net.Mime;

using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class DocumentRecognitionClient(IHttpClientFactory clients) : IDocumentRecognitionClient
{
    private const string RecognitionFailed = "Не удалось выполнить распознавание. Повторите попытку.";

    public async Task<byte[]> RecognizeDocumentAsync(Stream stream, string contentType, CancellationToken cancellationToken)
    {
        using StreamContent content = new(stream);
        content.Headers.ContentType = System.Net.Http.Headers.MediaTypeHeaderValue.Parse(contentType);
        return await PostForBytesAsync("recognize", content, cancellationToken);
    }

    public async Task<byte[]> ExtractFieldsAsync(ExtractRecognitionFieldsRequest input, CancellationToken cancellationToken)
    {
        using JsonContent content = JsonContent.Create(input with { Text = input.Text ?? "" });
        return await PostForBytesAsync("extract", content, cancellationToken);
    }

    public async Task<byte[]> ValidateRecognitionAsync(RecognitionFieldsRequest input, CancellationToken cancellationToken)
    {
        using JsonContent content = JsonContent.Create(input, options: CoreServiceJson.Options);
        return await PostForBytesAsync("validate", content, cancellationToken);
    }

    private async Task<byte[]> PostForBytesAsync(string path, HttpContent content, CancellationToken cancellationToken)
    {
        using HttpResponseMessage response = await PostToRecognizerAsync(path, content, cancellationToken);
        return await response.Content.ReadAsByteArrayAsync(cancellationToken);
    }

    private async Task<HttpResponseMessage> PostToRecognizerAsync(string path, HttpContent content, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient(CoreHttpClientNames.DocumentRecognizer);
        HttpResponseMessage response = await client.PostAsync(path, content, cancellationToken);
        if (response.IsSuccessStatusCode)
        {
            return response;
        }

        using (response)
        {
            string message = RecognitionFailed;
            bool shouldExposeDetails = response.StatusCode is HttpStatusCode.Conflict or HttpStatusCode.UnprocessableEntity;
            if (shouldExposeDetails && response.Content.Headers.ContentType?.MediaType == MediaTypeNames.Text.Plain)
            {
                message = await response.Content.ReadAsStringAsync(cancellationToken);
            }

            throw new HttpRequestException(message, null, response.StatusCode);
        }
    }
}