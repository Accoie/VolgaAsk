namespace VolgaAsk;

public interface IDocumentFiles
{
    Task SaveAsync(Guid chatId, Guid fileId, byte[] content, CancellationToken cancellationToken);

    void Delete(Guid chatId, Guid fileId);

    void Clear(Guid chatId);

    string? Find(Guid chatId, Guid fileId);
}