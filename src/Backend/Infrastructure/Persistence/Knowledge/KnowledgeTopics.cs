using System.Data.Common;

using Microsoft.EntityFrameworkCore;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeTopics(KnowledgeDbContext db, ILogger<KnowledgeTopics> logger) : IKnowledgeTopics
{
    public async Task<List<string>> GetTitlesAsync(int limit, CancellationToken cancellationToken)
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