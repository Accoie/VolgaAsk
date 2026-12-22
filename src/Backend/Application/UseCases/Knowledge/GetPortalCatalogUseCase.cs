using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class GetPortalCatalogUseCase(IKnowledgeReadRepository knowledgeReadRepository)
{
    public async Task<CatalogListing> ExecuteAsync(PaginationOptions window, CancellationToken cancellationToken)
    {
        List<PortalDocument> documents = await knowledgeReadRepository.GetPortalCatalogAsync(window, cancellationToken);
        PortalSync? sync = await knowledgeReadRepository.FindLastPortalSyncAsync(cancellationToken);
        return new CatalogListing(documents, sync);
    }
}