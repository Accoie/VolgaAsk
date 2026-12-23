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
    public async Task<string?> ExecuteAsync(AnswerSourceQuery query, CancellationToken cancellationToken)
    {
        AnswerSource[]? sources = await chatAttachmentRepository.FindAnswerSourcesAsync(query.Chat, query.TurnId, cancellationToken);
        AnswerSource? source = sources?.FirstOrDefault(entry => MatchesDocument(entry, query.DocumentId));
        if (source is null)
        {
            return null;
        }

        bool available = await knowledgeReadRepository.IsAvailableVersionAsync(query.DocumentId, source.Version, cancellationToken);
        return available ? pdfStorage.FindFilePath(query.DocumentId) : null;
    }

    private static bool MatchesDocument(AnswerSource source, Guid documentId)
    {
        if (string.IsNullOrWhiteSpace(source.Title))
        {
            return false;
        }

        return Guid.TryParse(source.DocumentId, out Guid id) && id == documentId;
    }
}