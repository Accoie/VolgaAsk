using VolgaAsk.Domain.Repositories;

namespace VolgaAsk.Application.UseCases.Knowledge;

public sealed class RequestKnowledgeDocumentDeletionUseCase(IKnowledgeRepository knowledgeRepository)
{
    public async Task<bool> ExecuteAsync(Guid documentId, CancellationToken cancellationToken)
    {
        return await knowledgeRepository.EnqueueDeletionAsync(documentId, cancellationToken) == 1;
    }
}