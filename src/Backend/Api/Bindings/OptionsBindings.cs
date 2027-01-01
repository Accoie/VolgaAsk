using Microsoft.Extensions.Options;

using VolgaAsk.Api.Options;
using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Infrastructure.Options;

namespace VolgaAsk.Api.Bindings;

internal static class OptionsBindings
{
    internal static void AddBackendOptions(this IServiceCollection services)
    {
        services.BindRequired<AccessOptions>(AccessOptions.SectionName);
        services.BindRequired<AssistantMessageOptions>(AssistantMessageOptions.SectionName);
        services.AddSingleton(provider => provider.GetRequiredService<IOptions<AssistantMessageOptions>>().Value);
        services.BindRequired<AdminOptions>(AdminOptions.SectionName);
        services.BindRequired<DatabaseOptions>(DatabaseOptions.SectionName)
            .Configure<IConfiguration>(DatabaseBindings.ConfigureConnections);
        services.BindRequired<RabbitMqOptions>(RabbitMqOptions.SectionName);
        services.BindRequired<ServiceOptions>(ServiceOptions.SectionName);
        services.BindRequired<StorageOptions>(StorageOptions.SectionName);
        services.BindRequired<UniversityOptions>(UniversityOptions.SectionName);
    }

    private static OptionsBuilder<T> BindRequired<T>(this IServiceCollection services, string section)
        where T : class
    {
        return services.AddOptions<T>()
            .BindConfiguration(section)
            .ValidateDataAnnotations()
            .ValidateOnStart();
    }
}