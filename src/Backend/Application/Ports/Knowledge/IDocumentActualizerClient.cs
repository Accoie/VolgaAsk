namespace VolgaAsk.Application.Ports.Knowledge;

public interface IDocumentActualizerClient
{
    Task RefreshCatalogAsync(CancellationToken cancellationToken);

    Task<Stream> OpenPreviewAsync(Guid catalogDocumentId, CancellationToken cancellationToken);

    Task<string?> ImportAsync(Guid catalogDocumentId, Guid documentId, string? checksum, CancellationToken cancellationToken);
}