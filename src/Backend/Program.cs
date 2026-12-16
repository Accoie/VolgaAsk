using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;
using Npgsql;
using RabbitMQ.Client;
using VolgaAsk;

const string ServiceRequestFailed = "Не удалось выполнить запрос к сервису.";

var builder = WebApplication.CreateBuilder(args);
var services = builder.Services;
var config = builder.Configuration;
var connection = config.GetConnectionString("App") ?? new NpgsqlConnectionStringBuilder
{
    Host = "app-db", Database = "volgaask", Username = "volgaask", Password = config["DB_PASSWORD"]
}.ConnectionString;

services.AddDbContext<AppDb>(options => options.UseNpgsql(connection));
var kbConnection = config["KB_CONNECTION"] ?? new NpgsqlConnectionStringBuilder
{
    Host = "pgvector", Database = "rag_service", Username = "rag_service",
    Password = config["KB_PASSWORD"] ?? throw new InvalidOperationException("Set KB_PASSWORD.")
}.ConnectionString;
services.AddDbContext<KbStore>(options => options.UseNpgsql(kbConnection));
services.AddSingleton<KbFiles>();
services.AddSingleton<PasswordHasher<Account>>();
services.AddSingleton<CredentialRules>();
services.AddAuthentication(CookieAuthenticationDefaults.AuthenticationScheme).AddCookie(Auth.Configure);
services.AddAuthorization(options => options.FallbackPolicy = new AuthorizationPolicyBuilder()
    .RequireAuthenticatedUser().Build());
services.AddDataProtection().PersistKeysToFileSystem(new DirectoryInfo(config["KEYS_DIR"] ?? "/app/keys"));
services.AddRateLimiter(options =>
{
    options.RejectionStatusCode = 429;
    options.AddPolicy("login", context => System.Threading.RateLimiting.RateLimitPartition.GetFixedWindowLimiter(
        context.Connection.RemoteIpAddress?.ToString() ?? "local", _ => new()
        {
            PermitLimit = 60, Window = TimeSpan.FromMinutes(1)
        }));
});
services.AddHttpClient<RagClient>(client =>
{
    client.BaseAddress = new Uri(config["RAG_URL"] ?? "http://rag:8000");
    client.Timeout = TimeSpan.FromMinutes(12);
});
foreach (var service in new[] { "intent-router", "generator", "template-management", "document-recognizer" })
    services.AddHttpClient(service, client =>
    {
        client.BaseAddress = new Uri($"http://{service}:8000");
        client.Timeout = TimeSpan.FromMinutes(10);
    });
services.AddHttpContextAccessor();
services.AddScoped<Documents>();
services.AddScoped<ChatRouting>();
services.AddScoped<ChatGeneration>();
services.AddSingleton(new ConnectionFactory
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
services.AddHttpClient(KbController.PortalClient).ConfigurePrimaryHttpMessageHandler(() => new HttpClientHandler
{
    AllowAutoRedirect = false,
    UseCookies = false,
});
services.AddHostedService<ReviewResultConsumer>();
services.AddHostedService<OutboxPublisher>();
services.AddControllers().AddJsonOptions(options => options.JsonSerializerOptions.Converters.Add(
    new JsonStringEnumConverter(allowIntegerValues: false)));
services.AddSwaggerGen();

var app = builder.Build();
var seed = args.Contains("--seed-university");
if (seed && !app.Environment.IsDevelopment())
    throw new InvalidOperationException("Демонстрационные аккаунты доступны только в Development.");
await DatabaseSetup.Initialize(app.Services, config);
if (seed)
{
    await UniversitySeed.Run(app.Services);
    return;
}
app.UseExceptionHandler(handler => handler.Run(async ctx =>
{
    ctx.Response.StatusCode = StatusCodes.Status502BadGateway;
    await ctx.Response.WriteAsJsonAsync(new { detail = ServiceRequestFailed });
}));
app.UseRouting();
app.UseRateLimiter();
app.UseAuthentication();
app.UseAuthorization();
app.UseSwagger();
app.UseSwaggerUI();
app.MapControllers();
app.Run();
