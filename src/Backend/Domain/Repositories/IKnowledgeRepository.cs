using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Domain.Repositories;

public interface IKnowledgeRepository
{
    Task<int> EnqueueDeletionAsync(Guid documentId, CancellationToken cancellationToken);

    Task<bool> TryRegisterAndEnqueueIndexingAsync(KnowledgeDocumentRegistration pdf, CancellationToken cancellationToken);
}