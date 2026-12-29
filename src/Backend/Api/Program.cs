using VolgaAsk.Api.Bindings;
using VolgaAsk.Api.Middleware;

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
        app.UseApiPipeline();
        await app.RunAsync();
    }

    private static void ConfigureServices(IServiceCollection services, IConfiguration configuration)
    {
        services.AddBackendOptions();
        services.AddDatabases();
        services.AddAccessControl();
        services.AddHttpClients();
        services.AddMessaging();
        services.AddUseCases(configuration);
        services.AddApi();
    }
}