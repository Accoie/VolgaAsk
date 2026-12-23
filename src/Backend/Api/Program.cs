using VolgaAsk.Api.Bindings;
using VolgaAsk.Api.Middleware;
using VolgaAsk.Infrastructure.Persistence.Initialization;

namespace VolgaAsk.Api;

public static class Program
{
    public static void Main(string[] args)
    {
        RunAsync(args).GetAwaiter().GetResult();
    }

    private static async Task RunAsync(string[] args)
    {
        WebApplicationBuilder builder = WebApplication.CreateBuilder(args);
        ConfigureServices(builder.Services, builder.Configuration);

        WebApplication app = builder.Build();
        await DatabaseInitializer.InitializeAsync(app.Services, builder.Configuration);
        app.UseApiPipeline();
        await app.RunAsync();
    }

    private static void ConfigureServices(IServiceCollection services, IConfiguration configuration)
    {
        services.AddDatabases(configuration);
        services.AddAccessControl(configuration);
        services.AddHttpClients(configuration);
        services.AddMessaging(configuration);
        services.AddUseCases(configuration);
        services.AddApi();
    }
}