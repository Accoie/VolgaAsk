using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Recognition;
using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Recognition;

using Xunit;

namespace VolgaAsk.Backend.Tests;

[Collection(nameof(PostgresTestDatabase))]
public sealed class RecognitionRepositoryTests
{
    [PostgresFact]
    public async Task TrySaveRecognitionAsync_OnlyAcceptsRetriesWithTheSameSource()
    {
        await using ApplicationDbContext db = PostgresTestDatabase.CreateContext();
        await db.Database.EnsureCreatedAsync();
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync();
        Account owner = new();
        owner.ChangeRole(Guid.NewGuid(), Role.Employee);
        db.Accounts.Add(owner);
        await db.SaveChangesAsync();

        Guid id = Guid.NewGuid();
        RecognitionFields fields = new("form", 1, []);
        RecognitionSubmission submission = new(owner.Id, id, fields, CreateSource(id, "first"));
        RecognitionRepository repository = new(db);

        Assert.True(await repository.TrySaveRecognitionAsync(submission, default));
        db.ChangeTracker.Clear();
        Assert.True(await repository.TrySaveRecognitionAsync(submission, default));
        db.ChangeTracker.Clear();
        RecognitionSubmission changed = submission with { Source = CreateSource(id, "changed") };
        Assert.False(await repository.TrySaveRecognitionAsync(changed, default));
    }

    private static OriginalFile CreateSource(Guid id, string transcript)
    {
        return new OriginalFile
        {
            Id = id,
            Filename = "source.pdf",
            ContentType = System.Net.Mime.MediaTypeNames.Application.Pdf,
            Content = [1, 2, 3],
            Transcript = transcript,
        };
    }
}