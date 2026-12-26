using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class PostgresFactAttribute : FactAttribute
{
    public PostgresFactAttribute(string variable = "TEST_ARCHIVE_DATABASE")
    {
        if (string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable(variable)))
        {
            Skip = $"Set {variable} to a dedicated PostgreSQL database.";
        }
    }
}