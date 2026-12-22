using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class ListKnowledgeDocumentsUseCase(IKnowledgeReadRepository knowledgeReadRepository)
{
    public Task<List<KnowledgeDocumentSummary>> ExecuteAsync(PaginationOptions window, CancellationToken cancellationToken)
    {
        return knowledgeReadRepository.ListKnowledgeDocumentsAsync(window, cancellationToken);
    }
}