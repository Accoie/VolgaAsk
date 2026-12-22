using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class RequestDocumentReviewUseCase(
    IChatAttachmentRepository chatAttachmentRepository,
    IGeneratedDocumentStorage documentStorage)
{
    public Task<DocumentReviewStatus?> ExecuteAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken)
    {
        if (documentStorage.FindFilePath(key.ChatId, fileId) is null)
        {
            return Task.FromResult<DocumentReviewStatus?>(null);
        }

        return chatAttachmentRepository.EnqueueReviewIfNeededAsync(key, fileId, cancellationToken);
    }
}