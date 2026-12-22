namespace VolgaAsk.Application.Ports.Knowledge;

public interface IOrphanedPdfCleanup
{
    Task RemovePdfIfUnregisteredAsync(Guid documentId);

    Task RemoveExpiredOrphansAsync(DateTime cutoff, int batchSize, CancellationToken cancellationToken);
}