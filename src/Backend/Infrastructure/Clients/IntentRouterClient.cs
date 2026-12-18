using System.Net;
using System.Net.Http.Json;
using System.Text.Json;

using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class IntentRouterClient(IHttpClientFactory clients) : IIntentClassifier
{
    private static readonly JsonSerializerOptions IntentJson = new(ServiceJson.Options)
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
    };

    public async Task<IntentDecision> ClassifyAsync(IntentRequest request, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient("intent-router");
        var payload = new
        {
            request.Question,
            request.Mode,
            request.History,
            request.Choice,
            document_state = request.DocumentState,
            document_message = request.DocumentMessage,
            request.Paused,
            routing_question = request.RoutingQuestion,
            has_previous_document = request.HasPreviousDocument,
        };
        using HttpResponseMessage response = await client.PostAsJsonAsync("intent", payload, ServiceJson.Options, cancellationToken);
        if (response.StatusCode == HttpStatusCode.ServiceUnavailable)
        {
            throw new ChatServiceException("Модель Волгатеха временно недоступна. Попробуйте позже.");
        }

        if (response.StatusCode == HttpStatusCode.BadGateway)
        {
            throw new ChatServiceException("Не удалось распознать действие. Повторите сообщение.");
        }

        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<IntentDecision>(IntentJson, cancellationToken)
            ?? throw new InvalidOperationException("Модуль классификации намерений не вернул результат.");
    }
}