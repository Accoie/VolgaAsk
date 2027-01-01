using System.Net;
using System.Net.Http.Json;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class ChatReplyGenerator(IHttpClientFactory clients) : IChatReplyGenerator
{
    public async Task<string> GenerateAsync(ChatReplyRequest request, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient(CoreHttpClientNames.ChatService);
        using HttpResponseMessage response = await client.PostAsJsonAsync("chat", request, CoreServiceJson.Options, cancellationToken);
        if (response.StatusCode is HttpStatusCode.ServiceUnavailable or HttpStatusCode.BadGateway)
        {
            throw new ChatServiceException("Не удалось получить ответ от модели. Попробуйте позже.");
        }

        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<string>(cancellationToken)
            ?? throw new InvalidDataException("Сервис чата не вернул ответ.");
    }
}