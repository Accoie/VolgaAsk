namespace VolgaAsk.Application.Ports.Knowledge;

public interface IDocumentActualizerClient
{
    Task<Stream> OpenPreviewAsync(Guid catalogId, CancellationToken cancellationToken);

    Task<bool> ImportAsync(Guid catalogId, Guid documentId, string checksum, CancellationToken cancellationToken);
}