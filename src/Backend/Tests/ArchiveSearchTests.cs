using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Recognition;

using Xunit;

namespace VolgaAsk.Backend.Tests;

[Collection(nameof(PostgresTestDatabase))]
public sealed class ArchiveSearchTests
{
    [PostgresFact]
    public async Task SearchRecognitionsAsync_WhenResultsArePaginated_FiltersByOwnerFirst()
    {
        await using ApplicationDbContext db = PostgresTestDatabase.CreateContext();
        await db.Database.EnsureCreatedAsync();
        await using Microsoft.EntityFrameworkCore.Storage.IDbContextTransaction transaction = await db.Database.BeginTransactionAsync();
        Account owner = new();
        owner.ChangeRole(Guid.NewGuid(), Role.Employee);
        db.Accounts.Add(owner);
        db.RecognizedDocuments.AddRange(CreateRecognizedDocument(owner.Id, "Иванов"), CreateRecognizedDocument(owner.Id, "Петров"));
        await db.SaveChangesAsync();

        RecognitionReadRepository recognitionReadRepository = new(db);
        List<RecognitionTemplateSummary> templates = [new(new TemplateVersion("form", 1), "Справка", "applicant")];
        (List<RecognitionSummary> Rows, int Total) page = await recognitionReadRepository.SearchRecognitionsAsync(owner.Id, new RecognitionSearchCriteria(1, 1, "СПРАВ"), templates, CancellationToken.None);
        Assert.Equal(2, page.Total);
        Assert.Single(page.Rows);
        (List<RecognitionSummary> Rows, int Total) matchingDocuments = await recognitionReadRepository.SearchRecognitionsAsync(owner.Id, new RecognitionSearchCriteria(Search: "иван"), templates, CancellationToken.None);
        Assert.Equal("Иванов", Assert.Single(matchingDocuments.Rows).Applicant);
        (List<RecognitionSummary> Rows, int Total) date = await recognitionReadRepository.SearchRecognitionsAsync(owner.Id, new RecognitionSearchCriteria(0, 40, "02.03.2026", 180), templates, CancellationToken.None);
        Assert.Equal(2, date.Total);
        (List<RecognitionSummary> Rows, int Total) otherOwnerDocuments = await recognitionReadRepository.SearchRecognitionsAsync(Guid.NewGuid(), new RecognitionSearchCriteria(Search: "иван"), templates, CancellationToken.None);
        Assert.Empty(otherOwnerDocuments.Rows);
    }

    private static RecognizedDocument CreateRecognizedDocument(Guid ownerId, string name)
    {
        return new RecognizedDocument
        {
            Id = Guid.NewGuid(),
            CreatedBy = ownerId,
            CreatedAt = new DateTimeOffset(2026, 3, 1, 23, 0, 0, TimeSpan.Zero),
            TemplateId = "form",
            Revision = 1,
            Values = System.Text.Json.JsonSerializer.Serialize(new { applicant = name }),
        };
    }
}