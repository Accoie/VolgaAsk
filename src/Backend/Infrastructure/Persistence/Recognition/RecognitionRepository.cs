using System.Text.Json;

using Microsoft.EntityFrameworkCore;

using Npgsql;

using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Recognition;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Persistence.Recognition;

public sealed class RecognitionRepository(ApplicationDbContext db) : IRecognitionRepository
{
    public async Task<bool> DeleteRecognitionAsync(Guid ownerId, Guid id, CancellationToken cancellationToken)
    {
        return await db.QueryOwnedRecognitions(ownerId).Where(row => row.Id == id).ExecuteDeleteAsync(cancellationToken) == 1;
    }

    public Task ClearRecognitionArchiveAsync(Guid ownerId, CancellationToken cancellationToken)
    {
        return db.QueryOwnedRecognitions(ownerId).ExecuteDeleteAsync(cancellationToken);
    }

    public async Task<bool> TrySaveRecognitionAsync(RecognitionSubmission submission, CancellationToken cancellationToken)
    {
        RecognizedDocument document = new()
        {
            Id = submission.Id,
            TemplateId = submission.Fields.TemplateId,
            Revision = submission.Fields.Revision,
            Values = JsonSerializer.Serialize(submission.Fields.Values, CoreServiceJson.Options),
            CreatedBy = submission.Owner,
            Source = submission.Source,
        };
        db.RecognizedDocuments.Add(document);
        try
        {
            await db.SaveChangesAsync(cancellationToken);
            return true;
        }
        catch (DbUpdateException error) when (error.InnerException is PostgresException { SqlState: PostgresErrorCodes.UniqueViolation })
        {
            return await MatchesSavedDocumentAsync(document, cancellationToken);
        }
    }

    private Task<bool> MatchesSavedDocumentAsync(RecognizedDocument document, CancellationToken cancellationToken)
    {
        OriginalFile? source = document.Source;
        IQueryable<RecognizedDocument> existing = db.RecognizedDocuments.AsNoTracking()
            .Where(row => row.Id == document.Id && row.CreatedBy == document.CreatedBy)
            .Where(row => row.TemplateId == document.TemplateId && row.Revision == document.Revision)
            .Where(row => row.Values == document.Values);
        if (source is null)
        {
            return existing.AnyAsync(row => row.Source == null, cancellationToken);
        }

        return existing.Where(row => row.Source != null)
            .Select(row => row.Source!)
            .Where(file => file.Filename == source.Filename && file.ContentType == source.ContentType)
            .Where(file => file.Transcript == source.Transcript)
            .AnyAsync(file => file.Content == source.Content, cancellationToken);
    }
}