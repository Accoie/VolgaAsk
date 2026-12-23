using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class GetDocumentReviewUseCase(IChatAttachmentRepository chatAttachmentRepository)
{
    public Task<DocumentReviewStatus?> ExecuteAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken)
    {
        return chatAttachmentRepository.FindDocumentReviewAsync(key, fileId, cancellationToken);
    }
}