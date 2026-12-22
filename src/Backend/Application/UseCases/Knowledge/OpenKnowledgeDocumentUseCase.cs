using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class OpenKnowledgeDocumentUseCase(IKnowledgeReadRepository knowledgeReadRepository, IPdfFileStorage pdfStorage)
{
    public async Task<PdfContent?> ExecuteAsync(Guid id, CancellationToken cancellationToken)
    {
        string? filename = await knowledgeReadRepository.FindFileNameAsync(id, cancellationToken);
        if (filename == null)
        {
            return null;
        }

        return new PdfContent(pdfStorage.OpenPdf(id), pdfStorage.GetDownloadFileName(filename));
    }
}