using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class ListAmendmentTargetsUseCase(IKnowledgeReadRepository knowledgeReadRepository)
{
    public Task<List<AmendmentTarget>> ExecuteAsync(PaginationOptions window, CancellationToken cancellationToken)
    {
        return knowledgeReadRepository.ListAmendmentTargetsAsync(window, cancellationToken);
    }
}