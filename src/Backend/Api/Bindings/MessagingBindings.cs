using Microsoft.Extensions.Options;

using RabbitMQ.Client;

using VolgaAsk.Infrastructure.Messaging;
using VolgaAsk.Infrastructure.Options;

namespace VolgaAsk.Api.Bindings;

internal static class MessagingBindings
{
    internal static void AddMessaging(this IServiceCollection services)
    {
        services.AddSingleton(provider =>
        {
            RabbitMqOptions broker = provider.GetRequiredService<IOptions<RabbitMqOptions>>().Value;
            return new ConnectionFactory
            {
                HostName = broker.Host,
                Port = broker.Port,
                UserName = broker.User,
                Password = broker.Password,
                RequestedConnectionTimeout = TimeSpan.FromSeconds(15),
                RequestedHeartbeat = TimeSpan.FromSeconds(30),
                AutomaticRecoveryEnabled = false,
                ConsumerDispatchConcurrency = 1,
            };
        });
        services.AddHostedService<ReviewResultConsumer>();
        services.AddHostedService<OutboxPublisher>();
        services.AddHostedService<OutboxCleanupWorker>();
    }
}