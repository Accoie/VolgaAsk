using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.Ports.Knowledge;

public interface IKnowledgeReadRepository
{
    Task<bool> IsAvailableVersionAsync(Guid id, string? version, CancellationToken cancellationToken);

    Task<List<AmendmentTarget>> ListAmendmentTargetsAsync(PaginationOptions window, CancellationToken cancellationToken);

    Task<KnowledgePage> GetKnowledgePageAsync(KnowledgeFilter filter, CancellationToken cancellationToken);

    Task<List<KnowledgeDocumentSummary>> ListKnowledgeDocumentsAsync(PaginationOptions window, CancellationToken cancellationToken);

    Task<List<PortalDocument>> GetPortalCatalogAsync(PaginationOptions window, CancellationToken cancellationToken);

    Task<PortalSync?> FindLastPortalSyncAsync(CancellationToken cancellationToken);

    Task<PortalDocument?> FindAvailableCatalogDocumentAsync(Guid catalogDocumentId, CancellationToken cancellationToken);

    Task<string?> FindFileNameAsync(Guid id, CancellationToken cancellationToken);
}