using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class PreviewPortalDocumentUseCase(
    IKnowledgeReadRepository knowledgeReadRepository,
    IPortalPdfClient portalDocuments,
    IPdfFileStorage pdfStorage)
{
    public async Task<PdfContent?> ExecuteAsync(Guid id, CancellationToken cancellationToken)
    {
        PortalDocument? entry = await knowledgeReadRepository.FindAvailableCatalogDocumentAsync(id, cancellationToken);
        if (entry == null)
        {
            return null;
        }

        Stream content = await portalDocuments.OpenPortalPreviewAsync(entry.Url, cancellationToken);
        return new(content, pdfStorage.GetDownloadFileName(entry.Filename));
    }
}