using System.Data.Common;

using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeDocumentTitleRepository(KnowledgeDbContext db, ILogger<KnowledgeDocumentTitleRepository> logger) : IKnowledgeDocumentTitleRepository
{
    public async Task<List<string>> GetDocumentTitlesAsync(int limit, CancellationToken cancellationToken)
    {
        try
        {
            return await db.Documents.Where(row => row.Status == KnowledgeDocument.Ready && row.Title.Trim() != "")
                .Select(row => row.Title).Distinct().OrderBy(title => title).Take(limit).ToListAsync(cancellationToken);
        }
        catch (Exception error) when (!cancellationToken.IsCancellationRequested && error is DbException or TimeoutException or OperationCanceledException)
        {
            logger.LogWarning(error, "Недоступны подсказки базы знаний");
            return [];
        }
    }
}