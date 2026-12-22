using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Ports.Documents;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class DownloadDocumentUseCase(
    IChatAttachmentRepository chatAttachmentRepository,
    IGeneratedDocumentStorage documentStorage)
{
    public async Task<(string Path, string Filename)?> ExecuteAsync(Guid ownerId, Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        string? title = await chatAttachmentRepository.FindDocumentTitleAsync(ownerId, chatId, fileId, cancellationToken);
        if (title is null || documentStorage.FindFilePath(chatId, fileId) is not string path)
        {
            return null;
        }

        return (path, title + ".docx");
    }
}