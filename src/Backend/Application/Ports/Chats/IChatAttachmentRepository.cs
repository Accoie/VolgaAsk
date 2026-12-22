using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Ports.Chats;

public interface IChatAttachmentRepository
{
    Task<AnswerSource[]?> FindAnswerSourcesAsync(Guid ownerId, Guid chatId, long turnId, CancellationToken cancellationToken);

    Task<DocumentReviewStatus?> EnqueueReviewIfNeededAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken);

    Task<DocumentReviewStatus?> FindDocumentReviewAsync(Guid ownerId, Guid chatId, Guid fileId, CancellationToken cancellationToken);

    Task<string?> FindDocumentTitleAsync(Guid ownerId, Guid chatId, Guid fileId, CancellationToken cancellationToken);
}