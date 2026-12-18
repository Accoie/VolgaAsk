using System.Net.Http.Json;

using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class DocumentGeneratorClient(IHttpClientFactory clients) : IDocumentGenerator
{
    public async Task<DocumentStep> SendAsync(DocumentRequest payload, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient("generator");
        using HttpResponseMessage response = await client.PostAsJsonAsync("message", payload, ServiceJson.Options, cancellationToken);
        if (response.StatusCode == System.Net.HttpStatusCode.Conflict)
        {
            throw new DocumentConflictException("Данные формы изменились. Обновите чат и повторите выбор.");
        }

        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<DocumentStep>(ServiceJson.Options, cancellationToken)
            ?? throw new InvalidOperationException("Генератор документов не вернул результат.");
    }
}