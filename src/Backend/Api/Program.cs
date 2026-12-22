using VolgaAsk.Api.Bindings;
using VolgaAsk.Api.Middleware;
using VolgaAsk.Infrastructure.Persistence.Initialization;

WebApplicationBuilder builder = WebApplication.CreateBuilder(args);
IServiceCollection services = builder.Services;
IConfiguration configuration = builder.Configuration;

services.AddDatabases(configuration);
services.AddAccessControl(configuration);
services.AddHttpClients(configuration);
services.AddMessaging(configuration);
services.AddUseCases(configuration);
services.AddApi();

WebApplication app = builder.Build();
await DatabaseInitializer.InitializeAsync(app.Services, configuration);
app.UseApiPipeline();
await app.RunAsync();