using System.Text.Json.Serialization;

using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;

using Npgsql;

using RabbitMQ.Client;

using VolgaAsk;
using VolgaAsk.Infrastructure.Clients;
using VolgaAsk.Infrastructure.Messaging;
using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Accounts;
using VolgaAsk.Infrastructure.Persistence.Chats;
using VolgaAsk.Infrastructure.Persistence.Initialization;
using VolgaAsk.Infrastructure.Persistence.Knowledge;
using VolgaAsk.Infrastructure.Persistence.Profiles;
using VolgaAsk.Infrastructure.Persistence.Recognition;
using VolgaAsk.Infrastructure.Security;
using VolgaAsk.Infrastructure.Serialization;
using VolgaAsk.Infrastructure.Storage;

WebApplicationBuilder builder = WebApplication.CreateBuilder(args);
IServiceCollection services = builder.Services;
ConfigurationManager config = builder.Configuration;
ConfigureDatabases(services, config);
ConfigureAccess(services, config);
ConfigureHttpClients(services, config);
ConfigureMessaging(services, config);
ConfigureUseCases(services);
services.AddControllers().AddJsonOptions(
    options =>
    {
        options.JsonSerializerOptions.Converters.Add(new FieldValueConverter());
        options.JsonSerializerOptions.Converters.Add(new JsonStringEnumConverter(allowIntegerValues: false));
    });
services.AddSwaggerGen();

WebApplication app = builder.Build();
bool seed = args.Contains("--seed-university");
if (seed && !app.Environment.IsDevelopment())
{
    throw new InvalidOperationException("Демонстрационные аккаунты доступны только в Development.");
}

await DatabaseInitializer.InitializeAsync(app.Services, config);
if (seed)
{
    using IServiceScope scope = app.Services.CreateScope();
    await scope.ServiceProvider.GetRequiredService<UniversityDemoSeeder>().SeedAsync();
    return;
}

ConfigurePipeline(app);
await app.RunAsync();

static void ConfigureUseCases(IServiceCollection services)
{
    services.AddScoped<UniversityDemoSeeder>();
    services.AddScoped<AccountProfileWriter>();
    services.AddScoped<IAccountRepository, AccountRepository>();
    services.AddScoped<AccountSessions>();
    services.AddScoped<AccountAdministration>();

    ConfigureChat(services);
    ConfigureRecognition(services);
    ConfigureKnowledgeBase(services);
}

static void ConfigureChat(IServiceCollection services)
{
    services.AddScoped<ChatRepository>();
    services.AddScoped<IChatHistory>(provider => provider.GetRequiredService<ChatRepository>());
    services.AddScoped<IChatRepository>(provider => provider.GetRequiredService<ChatRepository>());
    services.AddScoped<IChatProcessing>(provider => provider.GetRequiredService<ChatRepository>());
    services.AddScoped<StreamAnswer>();
    services.AddScoped<IChatAttachments, ChatAttachmentRepository>();
    services.AddSingleton<IDocumentFiles, GeneratedDocumentStorage>();
    services.AddScoped<IDocumentProfile, DocumentProfileReader>();
    services.AddScoped<IDocumentGenerator, DocumentGeneratorClient>();
    services.AddScoped<IIntentClassifier, IntentRouterClient>();
    services.AddScoped<FillDocument>();
    services.AddScoped<RouteMessage>();
    services.AddScoped<GenerateReply>();
    services.AddScoped<SendMessage>();
    services.AddScoped<ChatHistory>();
    services.AddScoped<ChatFiles>();
}

static void ConfigureRecognition(IServiceCollection services)
{
    services.AddScoped<IRecognitionRepository, RecognitionRepository>();
    services.AddScoped<TemplateManagementClient>();
    services.AddScoped<IFieldCatalog>(provider => provider.GetRequiredService<TemplateManagementClient>());
    services.AddScoped<RecognitionArchive>();
    services.AddScoped<DocumentRecognitionClient>();
    services.AddScoped<IFieldValidator>(provider => provider.GetRequiredService<DocumentRecognitionClient>());
    services.AddScoped<ConfirmRecognition>();
}

static void ConfigureKnowledgeBase(IServiceCollection services)
{
    services.AddScoped<KnowledgeRepository>();
    services.AddScoped<IKnowledgeRepository>(provider => provider.GetRequiredService<KnowledgeRepository>());
    services.AddScoped<KnowledgeBrowser>();
    services.AddScoped<IKnowledgeQueries, KnowledgeQueries>();
    services.AddSingleton<PdfFileStorage>();
    services.AddSingleton<IPortalDocuments, PortalPdfClient>();
    services.AddSingleton<IPdfFiles>(provider => provider.GetRequiredService<PdfFileStorage>());
    services.AddScoped<KnowledgeLibrary>();
}

static void ConfigureDatabases(IServiceCollection services, IConfiguration config)
{
    string connection = config.GetConnectionString("App") ?? new NpgsqlConnectionStringBuilder
    {
        Host = "app-db",
        Database = "volgaask",
        Username = "volgaask",
        Password = config["DB_PASSWORD"],
    }.ConnectionString;

    services.AddDbContext<ApplicationDbContext>(options => options.UseNpgsql(connection));
    string kbConnection = config["KB_CONNECTION"] ?? new NpgsqlConnectionStringBuilder
    {
        Host = "pgvector",
        Database = "rag_service",
        Username = "rag_service",
        Password = config["KB_PASSWORD"] ?? throw new InvalidOperationException("Set KB_PASSWORD."),
    }.ConnectionString;
    services.AddDbContext<KnowledgeDbContext>(options => options.UseNpgsql(kbConnection));
}

static void ConfigureAccess(IServiceCollection services, IConfiguration config)
{
    services.AddSingleton<PasswordHasher<Account>>();
    services.AddSingleton<IPasswordService, PasswordService>();
    services.AddSingleton<IRegistrationValidator, RegistrationValidator>();
    services.AddAuthentication(CookieAuthenticationDefaults.AuthenticationScheme).AddCookie(Auth.Configure);
    services.AddAuthorization(
        options => options.FallbackPolicy = new AuthorizationPolicyBuilder()
        .RequireAuthenticatedUser().Build());
    services.AddDataProtection().PersistKeysToFileSystem(new DirectoryInfo(config["KEYS_DIR"] ?? "/app/keys"));
    ConfigureLoginLimit(services, config);
}

static void ConfigureLoginLimit(IServiceCollection services, IConfiguration config)
{
    const int loginAttemptsPerMinute = 60;
    services.AddRateLimiter(options =>
    {
        options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
        if (config.GetValue<bool>("LoginLimitAtProxy"))
        {
            options.AddPolicy("login", _ => System.Threading.RateLimiting.RateLimitPartition.GetNoLimiter("proxy"));
            return;
        }

        options.AddPolicy(
            "login",
            context => System.Threading.RateLimiting.RateLimitPartition.GetFixedWindowLimiter(
                context.Connection.RemoteIpAddress?.ToString() ?? "local",
                _ => new()
                {
                    PermitLimit = loginAttemptsPerMinute,
                    Window = TimeSpan.FromMinutes(1),
                }));
    });
}

static void ConfigureHttpClients(IServiceCollection services, IConfiguration config)
{
    TimeSpan ragTimeout = TimeSpan.FromMinutes(12);
    TimeSpan serviceTimeout = TimeSpan.FromMinutes(10);
    services.AddHttpClient<IAnswerProvider, RagAnswerClient>(client =>
    {
        client.BaseAddress = new Uri(config["RAG_URL"] ?? "http://rag:8000");
        client.Timeout = ragTimeout;
    });
    foreach (string service in new[] { "intent-router", "generator", "template-management", "document-recognizer" })
    {
        services.AddHttpClient(service, client =>
        {
            client.BaseAddress = new Uri($"http://{service}:8000");
            client.Timeout = serviceTimeout;
        });
    }

    services.AddHttpClient(PortalPdfClient.PortalClient).ConfigurePrimaryHttpMessageHandler(
        () => new HttpClientHandler
        {
            AllowAutoRedirect = false,
            UseCookies = false,
        });
}

static void ConfigureMessaging(IServiceCollection services, IConfiguration config)
{
    services.AddSingleton(
        new ConnectionFactory
        {
            HostName = config["RABBITMQ_HOST"] ?? "rabbitmq",
            Port = config.GetValue("RABBITMQ_PORT", 5672),
            UserName = config["RABBITMQ_USER"] ?? throw new InvalidOperationException("Set RABBITMQ_USER."),
            Password = config["RABBITMQ_PASSWORD"] ?? throw new InvalidOperationException("Set RABBITMQ_PASSWORD."),
            RequestedConnectionTimeout = TimeSpan.FromSeconds(15),
            RequestedHeartbeat = TimeSpan.FromSeconds(30),
            AutomaticRecoveryEnabled = false,
            ConsumerDispatchConcurrency = 1,
        });
    services.AddHostedService<ReviewResultConsumer>();
    services.AddHostedService<OutboxPublisher>();
    services.AddHostedService<OutboxCleanupWorker>();
}

static void ConfigurePipeline(WebApplication app)
{
    app.UseExceptionHandler(handler => handler.Run(ApiErrors.WriteAsync));
    app.UseRouting();
    app.UseRateLimiter();
    app.UseAuthentication();
    app.UseAuthorization();
    app.UseSwagger();
    app.UseSwaggerUI();
    app.MapControllers();
}