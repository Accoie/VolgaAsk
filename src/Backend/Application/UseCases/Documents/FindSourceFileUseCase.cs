using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class FindSourceFileUseCase(
    IChatAttachmentRepository chatAttachmentRepository,
    IKnowledgeReadRepository knowledgeReadRepository,
    IPdfFileStorage pdfStorage)
{
    public async Task<string?> ExecuteAsync(ChatKey key, long turnId, Guid documentId, CancellationToken cancellationToken)
    {
        AnswerSource[]? saved = await chatAttachmentRepository.FindAnswerSourcesAsync(key.OwnerId, key.ChatId, turnId, cancellationToken);
        AnswerSource? source = saved?.FirstOrDefault(entry =>
            !string.IsNullOrWhiteSpace(entry.Title) && Guid.TryParse(entry.DocumentId, out Guid id) && id == documentId);
        if (source is null || !await knowledgeReadRepository.IsAvailableVersionAsync(documentId, source.Version, cancellationToken))
        {
            return null;
        }

        return pdfStorage.FindFilePath(documentId);
    }
}