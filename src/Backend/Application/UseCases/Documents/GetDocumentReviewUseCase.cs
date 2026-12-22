using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class GetDocumentReviewUseCase(IChatAttachmentRepository chatAttachmentRepository)
{
    public Task<DocumentReviewStatus?> ExecuteAsync(Guid ownerId, Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        return chatAttachmentRepository.FindDocumentReviewAsync(ownerId, chatId, fileId, cancellationToken);
    }
}