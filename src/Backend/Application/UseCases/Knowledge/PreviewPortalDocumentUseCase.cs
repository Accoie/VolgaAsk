using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class PreviewPortalDocumentUseCase(
    IKnowledgeReadRepository knowledgeReadRepository,
    IDocumentActualizerClient actualizer,
    IPdfFileStorage pdfStorage)
{
    public async Task<PdfContent?> ExecuteAsync(Guid id, CancellationToken cancellationToken)
    {
        PortalDocument? entry = await knowledgeReadRepository.FindAvailableCatalogDocumentAsync(id, cancellationToken);
        if (entry == null)
        {
            return null;
        }

        Stream content = await actualizer.OpenPreviewAsync(entry.Id, cancellationToken);
        return new(content, pdfStorage.GetDownloadFileName(entry.Filename));
    }
}