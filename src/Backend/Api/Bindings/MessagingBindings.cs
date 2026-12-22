using RabbitMQ.Client;

using VolgaAsk.Infrastructure.Messaging;

namespace VolgaAsk.Api.Bindings;

internal static class MessagingBindings
{
    internal static void AddMessaging(this IServiceCollection services, IConfiguration configuration)
    {
        services.AddSingleton(
            new ConnectionFactory
            {
                HostName = configuration["RABBITMQ_HOST"] ?? "rabbitmq",
                Port = configuration.GetValue("RABBITMQ_PORT", 5672),
                UserName = configuration["RABBITMQ_USER"] ?? throw new InvalidOperationException("Set RABBITMQ_USER."),
                Password = configuration["RABBITMQ_PASSWORD"] ?? throw new InvalidOperationException("Set RABBITMQ_PASSWORD."),
                RequestedConnectionTimeout = TimeSpan.FromSeconds(15),
                RequestedHeartbeat = TimeSpan.FromSeconds(30),
                AutomaticRecoveryEnabled = false,
                ConsumerDispatchConcurrency = 1,
            });
        services.AddHostedService<ReviewResultConsumer>();
        services.AddHostedService<OutboxPublisher>();
        services.AddHostedService<OutboxCleanupWorker>();
    }
}