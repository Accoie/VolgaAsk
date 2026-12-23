using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Ports.Chats;

public interface IChatAttachmentRepository
{
    Task<AnswerSource[]?> FindAnswerSourcesAsync(ChatKey key, long turnId, CancellationToken cancellationToken);

    Task<DocumentReviewStatus?> EnqueueReviewIfNeededAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken);

    Task<DocumentReviewStatus?> FindDocumentReviewAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken);

    Task<string?> FindDocumentTitleAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken);
}