using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Documents;

public interface IOrphanedDocumentCleanup
{
    Task RemoveExpiredOrphansAsync(int batchSize, CancellationToken cancellationToken);

    Task RemoveUnreferencedDocumentAsync(ChatFileKey key);
}