using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Documents;

public interface IGeneratedDocumentStorage
{
    IEnumerable<ChatFileKey> EnumerateDocumentsOlderThan(DateTime cutoff);

    Task SaveDocumentAsync(ChatFileKey key, byte[] content, CancellationToken cancellationToken);

    void DeleteDocument(ChatFileKey key);

    void DeleteChatFiles(Guid chatId);

    string? FindFilePath(ChatFileKey key);
}