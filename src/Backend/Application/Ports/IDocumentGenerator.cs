namespace VolgaAsk;

public interface IDocumentGenerator
{
    Task<DocumentStep> SendAsync(DocumentRequest payload, CancellationToken cancellationToken);
}