using Microsoft.AspNetCore.DataProtection.KeyManagement;
using Microsoft.AspNetCore.DataProtection.Repositories;
using Microsoft.AspNetCore.RateLimiting;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

using Npgsql;

using VolgaAsk.Api.Bindings;
using VolgaAsk.Api.Options;
using VolgaAsk.Infrastructure.Clients;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class BackendOptionsTests
{
    [Theory]
    [InlineData("Access:KeysDirectory", " ")]
    [InlineData("Assistant:Messages:TemplateSelection", " ")]
    [InlineData("Assistant:Messages:Clarification", "")]
    [InlineData("Assistant:Messages:Cancellation", "")]
    [InlineData("Assistant:Messages:CancellationPrompt", "")]
    [InlineData("Assistant:Messages:NamedCancellationPrompt", "")]
    [InlineData("Services:Clients:chat-service", "relative")]
    [InlineData("Admin:Login", "")]
    [InlineData("Databases:AppPassword", "")]
    [InlineData("Databases:Knowledge", "invalid")]
    [InlineData("RabbitMQ:Port", "65536")]
    [InlineData("Services:Clients:generator", "relative")]
    [InlineData("Services:RagUrl", "file:///tmp")]
    [InlineData("Services:Timeout", "00:00:00")]
    [InlineData("Storage:KnowledgeRoot", "")]
    [InlineData("University:ActiveStatus", "")]
    public void StartupRejectsInvalidSettings(string key, string value)
    {
        IConfiguration configuration = CreateConfiguration();
        configuration[key] = value;
        using ServiceProvider provider = CreateProvider(configuration);

        IStartupValidator validator = provider.GetRequiredService<IStartupValidator>();
        OptionsValidationException error = Assert.Throws<OptionsValidationException>(validator.Validate);

        Assert.DoesNotContain("private-value", error.Message);
    }

    [Fact]
    public void ConnectionStringsOverrideIndividualDatabaseSettings()
    {
        IConfiguration configuration = CreateConfiguration();
        configuration["ConnectionStrings:App"] = "Host=external-app";
        configuration["Databases:AppPassword"] = null;
        using ServiceProvider provider = CreateProvider(configuration);

        provider.GetRequiredService<IStartupValidator>().Validate();
        DatabaseOptions databases = provider.GetRequiredService<IOptions<DatabaseOptions>>().Value;
        NpgsqlConnectionStringBuilder app = new(databases.App);
        NpgsqlConnectionStringBuilder knowledge = new(databases.Knowledge);

        Assert.Equal("external-app", app.Host);
        Assert.Null(app.Password);
        Assert.Equal("private-value", knowledge.Password);
    }

    [Fact]
    public void NamedClientUsesConfiguredEndpointAndTimeout()
    {
        IConfiguration configuration = CreateConfiguration();
        configuration["Services:Clients:generator"] = "https://example.test/";
        configuration["Services:Timeout"] = "00:00:45";
        using ServiceProvider provider = CreateProvider(configuration);

        IHttpClientFactory clients = provider.GetRequiredService<IHttpClientFactory>();
        using HttpClient generator = clients.CreateClient(CoreHttpClientNames.DocumentGenerator);

        Assert.Equal(new Uri("https://example.test/"), generator.BaseAddress);
        Assert.Equal(TimeSpan.FromSeconds(45), generator.Timeout);
    }

    [Fact]
    public void AccessSettingsConfigureKeyStorageAndRateLimiter()
    {
        IConfiguration configuration = CreateConfiguration();
        configuration["Access:KeysDirectory"] = AppContext.BaseDirectory;
        using ServiceProvider provider = CreateProvider(configuration);

        KeyManagementOptions keys = provider.GetRequiredService<IOptions<KeyManagementOptions>>().Value;
        RateLimiterOptions limiter = provider.GetRequiredService<IOptions<RateLimiterOptions>>().Value;

        FileSystemXmlRepository repository = Assert.IsType<FileSystemXmlRepository>(keys.XmlRepository);
        Assert.Equal(AppContext.BaseDirectory, repository.Directory.FullName);
        Assert.Equal(429, limiter.RejectionStatusCode);
    }

    private static ServiceProvider CreateProvider(IConfiguration configuration)
    {
        ServiceCollection services = new();
        services.AddSingleton(configuration);
        services.AddBackendOptions();
        services.AddHttpClients();
        services.AddAccessControl();
        return services.BuildServiceProvider();
    }

    private static IConfiguration CreateConfiguration()
    {
        IConfiguration configuration = new ConfigurationBuilder().AddJsonFile("appsettings.json").AddInMemoryCollection().Build();
        configuration["Admin:Login"] = "admin";
        configuration["Admin:Name"] = "Test";
        configuration["Admin:Password"] = "private-value";
        configuration["RabbitMQ:Host"] = "localhost";
        configuration["RabbitMQ:Port"] = "5672";
        configuration["RabbitMQ:User"] = "worker";
        configuration["RabbitMQ:Password"] = "private-value";
        configuration["Databases:AppPassword"] = "private-value";
        configuration["Databases:KnowledgePassword"] = "private-value";
        return configuration;
    }
}