using Microsoft.Extensions.Options;

using VolgaAsk.Api.Options;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Infrastructure.Clients;

namespace VolgaAsk.Api.Bindings;

internal static class HttpClientBindings
{
    internal static void AddHttpClients(this IServiceCollection services)
    {
        services.AddHttpClient<IQuestionAnswerProvider, QuestionAnswerProvider>()
            .ConfigureHttpClient((provider, client) =>
            {
                ServiceOptions endpoints = provider.GetRequiredService<IOptions<ServiceOptions>>().Value;
                client.BaseAddress = endpoints.RagUrl;
                client.Timeout = endpoints.RagTimeout;
            });

        foreach (string name in CoreHttpClientNames.All)
        {
            services.AddHttpClient(name, (provider, client) =>
            {
                ServiceOptions endpoints = provider.GetRequiredService<IOptions<ServiceOptions>>().Value;
                client.BaseAddress = endpoints.Clients[name];
                client.Timeout = endpoints.Timeout;
            });
        }
    }
}