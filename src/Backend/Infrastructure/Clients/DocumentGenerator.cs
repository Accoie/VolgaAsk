using System.Net.Http.Json;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class DocumentGenerator(IHttpClientFactory clients) : IDocumentGenerator
{
    public async Task<DocumentGenerationStep> GenerateStepAsync(DocumentGenerationRequest payload, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient(CoreHttpClientNames.DocumentGenerator);
        using HttpResponseMessage response = await client.PostAsJsonAsync("message", payload, CoreServiceJson.Options, cancellationToken);
        if (response.StatusCode == System.Net.HttpStatusCode.Conflict)
        {
            throw new DocumentConflictException("Данные формы изменились. Обновите чат и повторите выбор.");
        }

        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<DocumentGenerationStep>(CoreServiceJson.Options, cancellationToken)
            ?? throw new InvalidOperationException("Генератор документов не вернул результат.");
    }
}