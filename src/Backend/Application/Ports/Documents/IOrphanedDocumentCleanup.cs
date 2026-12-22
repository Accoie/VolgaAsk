namespace VolgaAsk.Application.Ports.Documents;

public interface IOrphanedDocumentCleanup
{
    Task RemoveExpiredOrphansAsync(int batchSize, CancellationToken cancellationToken);

    Task RemoveUnreferencedDocumentAsync(Guid chatId, Guid fileId);
}