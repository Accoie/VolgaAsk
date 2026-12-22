using Microsoft.EntityFrameworkCore;

using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Chats;
using VolgaAsk.Infrastructure.Persistence.Knowledge;
using VolgaAsk.Infrastructure.Storage;

namespace VolgaAsk.Infrastructure.Messaging;

public sealed class OutboxCleanupWorker(
    IServiceScopeFactory scopes,
    PdfFileStorage files,
    ILogger<OutboxCleanupWorker> logger) : BackgroundService
{
    private const int FileBatchSize = 500;
    private static readonly TimeSpan CleanupInterval = TimeSpan.FromHours(1);
    private static readonly TimeSpan PublishedRetention = TimeSpan.FromDays(7);

    private static readonly TimeSpan RetryInterval = TimeSpan.FromSeconds(3);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            TimeSpan delay = CleanupInterval;
            try
            {
                await CleanupAsync(stoppingToken);
            }
            catch (Exception error) when (!stoppingToken.IsCancellationRequested)
            {
                logger.LogWarning(error, "Не удалось очистить опубликованные команды и временные файлы");
                delay = RetryInterval;
            }

            await Task.Delay(delay, stoppingToken);
        }
    }

    private async Task CleanupAsync(CancellationToken cancellationToken)
    {
        await using AsyncServiceScope scope = scopes.CreateAsyncScope();
        KnowledgeDbContext store = scope.ServiceProvider.GetRequiredService<KnowledgeDbContext>();
        DateTime cutoff = DateTime.UtcNow - PublishedRetention;
        ApplicationDbContext db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
        await db.ReviewOutbox.Where(message => message.PublishedAt < cutoff && message.Turn.ReviewState != ReviewState.Pending)
            .ExecuteDeleteAsync(cancellationToken);
        OrphanedDocumentCleanup documents = scope.ServiceProvider.GetRequiredService<OrphanedDocumentCleanup>();
        await documents.RunAsync(FileBatchSize, cancellationToken);
        await store.Outbox.Where(message => message.PublishedAt < cutoff).ExecuteDeleteAsync(cancellationToken);

        KnowledgeRepository repository = scope.ServiceProvider.GetRequiredService<KnowledgeRepository>();
        IEnumerable<Guid> originals = files.EnumerateOldOriginals(DateTime.UtcNow - CleanupInterval);
        foreach (Guid[] batch in originals.Chunk(FileBatchSize))
        {
            await repository.RemoveUnregisteredFilesAsync(batch, cancellationToken);
        }
    }
}