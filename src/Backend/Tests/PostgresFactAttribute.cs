using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class PostgresFactAttribute : FactAttribute
{
    public PostgresFactAttribute()
    {
        if (string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("TEST_ARCHIVE_DATABASE")))
        {
            Skip = "Set TEST_ARCHIVE_DATABASE to a dedicated PostgreSQL database.";
        }
    }
}