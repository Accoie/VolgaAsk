namespace VolgaAsk;

public interface IKnowledgeQueries
{
    Task<bool> IsAvailableVersionAsync(Guid id, string? version, CancellationToken cancellationToken);

    Task<List<AmendmentTarget>> GetTargetsAsync(ListWindow window, CancellationToken cancellationToken);

    Task<KnowledgePage> GetPageAsync(KnowledgeFilter filter, CancellationToken cancellationToken);

    Task<List<KbDocument>> GetDocumentsAsync(ListWindow window, CancellationToken cancellationToken);

    Task<List<PortalDocument>> GetCatalogAsync(ListWindow window, CancellationToken cancellationToken);

    Task<PortalSync?> FindLastSyncAsync(CancellationToken cancellationToken);

    Task<PortalDocument?> FindAvailableCatalogDocumentAsync(Guid catalogId, CancellationToken cancellationToken);

    Task<string?> FindFilenameAsync(Guid id, CancellationToken cancellationToken);
}