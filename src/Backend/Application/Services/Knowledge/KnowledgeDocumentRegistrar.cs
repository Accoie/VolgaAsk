using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.Services.Knowledge;

public sealed class KnowledgeDocumentRegistrar(
    IKnowledgeRepository knowledgeRepository,
    IPdfFileStorage pdfStorage,
    IOrphanedPdfCleanup pdfCleanup)
{
    internal async Task<Guid?> RegisterDocumentAsync(KnowledgeDocumentRegistration registration, CancellationToken cancellationToken)
    {
        try
        {
            if (await knowledgeRepository.TryRegisterAndEnqueueIndexingAsync(registration, cancellationToken))
            {
                return registration.Id;
            }
        }
        catch
        {
            await pdfCleanup.RemovePdfIfUnregisteredAsync(registration.Id);
            throw;
        }

        pdfStorage.DeletePdf(registration.Id);
        return null;
    }
}