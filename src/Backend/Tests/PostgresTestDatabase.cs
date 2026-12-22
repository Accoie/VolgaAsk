using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;

using VolgaAsk.Infrastructure.Persistence;

namespace VolgaAsk.Backend.Tests;

internal static class PostgresTestDatabase
{
    internal static ApplicationDbContext CreateContext()
    {
        DbContextOptions<ApplicationDbContext> options = new DbContextOptionsBuilder<ApplicationDbContext>()
            .UseNpgsql(Environment.GetEnvironmentVariable("TEST_ARCHIVE_DATABASE"))
            .Options;
        IConfigurationRoot configuration = new ConfigurationBuilder().AddInMemoryCollection().Build();
        configuration["University:ActiveStatus"] = "active";
        return new ApplicationDbContext(options, configuration);
    }
}