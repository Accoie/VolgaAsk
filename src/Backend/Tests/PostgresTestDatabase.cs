using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;

using VolgaAsk.Infrastructure.Options;
using VolgaAsk.Infrastructure.Persistence;

namespace VolgaAsk.Backend.Tests;

internal static class PostgresTestDatabase
{
    internal static ApplicationDbContext CreateContext()
    {
        DbContextOptions<ApplicationDbContext> options = new DbContextOptionsBuilder<ApplicationDbContext>()
            .UseNpgsql(Environment.GetEnvironmentVariable("TEST_ARCHIVE_DATABASE"))
            .Options;
        UniversityOptions university = new() { ActiveStatus = "active", ApplicantNameSource = "full_name" };
        return new ApplicationDbContext(options, Options.Create(university));
    }
}