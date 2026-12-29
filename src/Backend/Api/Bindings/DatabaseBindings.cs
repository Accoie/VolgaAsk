using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;

using Npgsql;

using VolgaAsk.Api.Options;
using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Initialization;
using VolgaAsk.Infrastructure.Persistence.Knowledge;

namespace VolgaAsk.Api.Bindings;

internal static class DatabaseBindings
{
    internal static void AddDatabases(this IServiceCollection services)
    {
        services.AddDbContext<ApplicationDbContext>((provider, options) =>
        {
            DatabaseOptions databases = provider.GetRequiredService<IOptions<DatabaseOptions>>().Value;
            options.UseNpgsql(databases.App);
        });
        services.AddDbContext<KnowledgeDbContext>((provider, options) =>
        {
            DatabaseOptions databases = provider.GetRequiredService<IOptions<DatabaseOptions>>().Value;
            options.UseNpgsql(databases.Knowledge);
        });
        services.AddHostedService<DatabaseInitializer>();
    }

    internal static void ConfigureConnections(DatabaseOptions databases, IConfiguration configuration)
    {
        databases.App = BuildConnection(
            configuration.GetConnectionString(nameof(databases.App)), databases.App, databases.AppPassword);
        databases.Knowledge = BuildConnection(
            configuration.GetConnectionString(nameof(databases.Knowledge)), databases.Knowledge, databases.KnowledgePassword);
    }

    private static string? BuildConnection(string? connectionString, string? defaults, string? password)
    {
        if (connectionString is not null)
        {
            return ValidateConnection(connectionString);
        }

        if (string.IsNullOrWhiteSpace(defaults) || string.IsNullOrWhiteSpace(password))
        {
            return null;
        }

        return ValidateConnection(defaults, password);
    }

    private static string? ValidateConnection(string settings, string? password = null)
    {
        try
        {
            NpgsqlConnectionStringBuilder connection = new(settings);
            if (password is not null)
            {
                connection.Password = password;
            }

            return string.IsNullOrWhiteSpace(connection.Host) ? null : connection.ConnectionString;
        }
        catch (ArgumentException)
        {
            return null;
        }
    }
}