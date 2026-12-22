using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class GetKnowledgePageUseCase(IKnowledgeReadRepository knowledgeReadRepository)
{
    public async Task<KnowledgePage> ExecuteAsync(KnowledgeFilter filter, CancellationToken cancellationToken)
    {
        KnowledgePage page = await knowledgeReadRepository.GetKnowledgePageAsync(filter, cancellationToken);
        if (filter.Section == KnowledgeSection.Library)
        {
            return page;
        }

        PortalSync? sync = await knowledgeReadRepository.FindLastPortalSyncAsync(cancellationToken);
        return page with { Sync = sync };
    }
}