using Microsoft.EntityFrameworkCore;

namespace VolgaAsk.Infrastructure.Persistence.Recognition;

internal static class RecognitionAccessQueries
{
    internal static IQueryable<RecognizedDocument> QueryOwnedRecognitions(this ApplicationDbContext db, Guid ownerId)
    {
        return db.RecognizedDocuments.AsNoTracking().Where(row => row.CreatedBy == ownerId);
    }
}