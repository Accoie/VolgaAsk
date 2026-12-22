using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Infrastructure.Clients;

namespace VolgaAsk.Api.Bindings;

internal static class HttpClientBindings
{
    internal static void AddHttpClients(this IServiceCollection services, IConfiguration configuration)
    {
        AddRagClient(services, configuration);
        AddCoreClients(services, configuration);
        services.AddHttpClient(PortalPdfClient.PortalClient).ConfigurePrimaryHttpMessageHandler(
            () => new HttpClientHandler
            {
                AllowAutoRedirect = false,
                UseCookies = false,
            });
    }

    private static void AddRagClient(IServiceCollection services, IConfiguration configuration)
    {
        TimeSpan ragTimeout = configuration.GetValue<TimeSpan>("Services:RagTimeout");
        services.AddHttpClient<IQuestionAnswerProvider, QuestionAnswerProvider>(client =>
        {
            client.BaseAddress = new Uri(configuration["RAG_URL"] ?? configuration.GetRequiredSection("Services:RagUrl").Value!);
            client.Timeout = ragTimeout;
        });
    }

    private static void AddCoreClients(IServiceCollection services, IConfiguration configuration)
    {
        TimeSpan serviceTimeout = configuration.GetValue<TimeSpan>("Services:Timeout");
        foreach (IConfigurationSection service in configuration.GetRequiredSection("Services:Clients").GetChildren())
        {
            services.AddHttpClient(service.Key, client =>
            {
                client.BaseAddress = new Uri(service.Value ?? throw new InvalidOperationException($"Set {service.Path}."));
                client.Timeout = serviceTimeout;
            });
        }
    }
}