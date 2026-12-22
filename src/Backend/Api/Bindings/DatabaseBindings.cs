using Microsoft.EntityFrameworkCore;

using Npgsql;

using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Knowledge;

namespace VolgaAsk.Api.Bindings;

internal static class DatabaseBindings
{
    internal static void AddDatabases(this IServiceCollection services, IConfiguration configuration)
    {
        string connection = configuration.GetConnectionString("App") ?? BuildConnection(configuration, "App", "DB_PASSWORD");
        string kbConnection = configuration["KB_CONNECTION"] ?? BuildConnection(configuration, "Knowledge", "KB_PASSWORD");
        services.AddDbContext<ApplicationDbContext>(options => options.UseNpgsql(connection));
        services.AddDbContext<KnowledgeDbContext>(options => options.UseNpgsql(kbConnection));
    }

    private static string BuildConnection(IConfiguration configuration, string database, string passwordKey)
    {
        string defaults = configuration[$"Databases:{database}"] ?? throw new InvalidOperationException($"Set Databases:{database}.");
        NpgsqlConnectionStringBuilder connection = new(defaults)
        {
            Password = configuration[passwordKey] ?? throw new InvalidOperationException($"Set {passwordKey}."),
        };
        return connection.ConnectionString;
    }
}