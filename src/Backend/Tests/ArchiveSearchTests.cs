using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;

using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Recognition;

using Xunit;

namespace VolgaAsk.Tests;

public sealed class ArchiveSearchTests
{
    [PostgresFact]
    public async Task SearchAsync_FiltersOwnedDocumentsBeforePagination()
    {
        DbContextOptions<ApplicationDbContext> options = new DbContextOptionsBuilder<ApplicationDbContext>()
            .UseNpgsql(Environment.GetEnvironmentVariable("TEST_ARCHIVE_DATABASE"))
            .Options;
        IConfigurationRoot config = new ConfigurationBuilder().AddInMemoryCollection().Build();
        config["University:ActiveStatus"] = "active";
        await using ApplicationDbContext db = new(options, config);
        await db.Database.EnsureCreatedAsync();
        await using Microsoft.EntityFrameworkCore.Storage.IDbContextTransaction transaction = await db.Database.BeginTransactionAsync();
        Account owner = new();
        owner.ChangeRole(Guid.NewGuid(), Role.Employee);
        db.Accounts.Add(owner);
        db.RecognizedDocuments.AddRange(CreateDocument(owner.Id, "Иванов"), CreateDocument(owner.Id, "Петров"));
        await db.SaveChangesAsync();

        RecognitionRepository repository = new(db);
        List<ArchiveTemplate> templates = [new(new TemplateVersion("form", 1), "Справка", "applicant")];
        (List<RecognitionSummary> Rows, int Total) page = await repository.SearchAsync(owner.Id, new ArchivePage(1, 1, "СПРАВ"), templates, CancellationToken.None);
        Assert.Equal(2, page.Total);
        Assert.Single(page.Rows);
        (List<RecognitionSummary> Rows, int Total) name = await repository.SearchAsync(owner.Id, new ArchivePage(Search: "иван"), templates, CancellationToken.None);
        Assert.Equal("Иванов", Assert.Single(name.Rows).Applicant);
        (List<RecognitionSummary> Rows, int Total) date = await repository.SearchAsync(owner.Id, new ArchivePage(0, 40, "02.03.2026", 180), templates, CancellationToken.None);
        Assert.Equal(2, date.Total);
        (List<RecognitionSummary> Rows, int Total) other = await repository.SearchAsync(Guid.NewGuid(), new ArchivePage(Search: "иван"), templates, CancellationToken.None);
        Assert.Empty(other.Rows);
    }

    private static RecognizedDocument CreateDocument(Guid owner, string name)
    {
        return new RecognizedDocument
        {
            Id = Guid.NewGuid(),
            CreatedBy = owner,
            CreatedAt = new DateTimeOffset(2026, 3, 1, 23, 0, 0, TimeSpan.Zero),
            TemplateId = "form",
            Revision = 1,
            Values = System.Text.Json.JsonSerializer.Serialize(new { applicant = name }),
        };
    }

    private sealed class PostgresFactAttribute : FactAttribute
    {
        public PostgresFactAttribute()
        {
            if (string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("TEST_ARCHIVE_DATABASE")))
            {
                Skip = "Set TEST_ARCHIVE_DATABASE to a dedicated PostgreSQL database.";
            }
        }
    }
}