using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Knowledge;

namespace VolgaAsk.Infrastructure.Messaging;

public sealed class OutboxCleanupWorker(
    IServiceScopeFactory scopes,
    ILogger<OutboxCleanupWorker> logger) : BackgroundService
{
    private const int FileBatchSize = 500;
    private static readonly TimeSpan s_cleanupInterval = TimeSpan.FromHours(1);
    private static readonly TimeSpan s_publishedRetention = TimeSpan.FromDays(7);

    private static readonly TimeSpan s_retryInterval = TimeSpan.FromSeconds(3);

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            TimeSpan delay = s_cleanupInterval;
            try
            {
                await RemoveExpiredMessagesAndFilesAsync(stoppingToken);
            }
            catch (Exception error) when (!stoppingToken.IsCancellationRequested)
            {
                logger.LogWarning(error, "Не удалось очистить опубликованные команды и временные файлы");
                delay = s_retryInterval;
            }

            await Task.Delay(delay, stoppingToken);
        }
    }

    private async Task RemoveExpiredMessagesAndFilesAsync(CancellationToken cancellationToken)
    {
        await using AsyncServiceScope scope = scopes.CreateAsyncScope();
        KnowledgeDbContext knowledgeDb = scope.ServiceProvider.GetRequiredService<KnowledgeDbContext>();
        DateTime cutoff = DateTime.UtcNow - s_publishedRetention;
        ApplicationDbContext db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
        await db.ReviewOutbox.Where(message => message.PublishedAt < cutoff && message.Turn.ReviewState != ReviewState.Pending)
            .ExecuteDeleteAsync(cancellationToken);
        IOrphanedDocumentCleanup documentCleanup = scope.ServiceProvider.GetRequiredService<IOrphanedDocumentCleanup>();
        await documentCleanup.RemoveExpiredOrphansAsync(FileBatchSize, cancellationToken);
        await knowledgeDb.Outbox.Where(message => message.PublishedAt < cutoff).ExecuteDeleteAsync(cancellationToken);

        IOrphanedPdfCleanup pdfCleanup = scope.ServiceProvider.GetRequiredService<IOrphanedPdfCleanup>();
        await pdfCleanup.RemoveExpiredOrphansAsync(DateTime.UtcNow - s_cleanupInterval, FileBatchSize, cancellationToken);
    }
}