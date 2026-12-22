namespace VolgaAsk.Application.Ports.Documents;

public interface IGeneratedDocumentStorage
{
    IEnumerable<(Guid ChatId, Guid FileId)> EnumerateDocumentsOlderThan(DateTime cutoff);

    Task SaveDocumentAsync(Guid chatId, Guid fileId, byte[] content, CancellationToken cancellationToken);

    void DeleteDocument(Guid chatId, Guid fileId);

    void DeleteChatFiles(Guid chatId);

    string? FindFilePath(Guid chatId, Guid fileId);
}