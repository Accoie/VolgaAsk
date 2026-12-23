using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class DownloadDocumentUseCase(
    IChatAttachmentRepository chatAttachmentRepository,
    IGeneratedDocumentStorage documentStorage)
{
    public async Task<(string Path, string Filename)?> ExecuteAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken)
    {
        string? title = await chatAttachmentRepository.FindDocumentTitleAsync(key, fileId, cancellationToken);
        if (title is null)
        {
            return null;
        }

        ChatFileKey file = new(key.ChatId, fileId);
        if (documentStorage.FindFilePath(file) is not string path)
        {
            return null;
        }

        return (path, title + DocumentUploadRules.DocxExtension);
    }
}