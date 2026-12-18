namespace VolgaAsk.Infrastructure.Storage;

public sealed class GeneratedDocumentStorage : IDocumentFiles
{
    public async Task SaveAsync(Guid chatId, Guid fileId, byte[] content, CancellationToken cancellationToken)
    {
        Directory.CreateDirectory(GetFolder(chatId));
        await File.WriteAllBytesAsync(GetPath(chatId, fileId), content, cancellationToken);
    }

    public void Delete(Guid chatId, Guid fileId)
    {
        File.Delete(GetPath(chatId, fileId));
    }

    public void Clear(Guid chatId)
    {
        if (Directory.Exists(GetFolder(chatId)))
        {
            Directory.Delete(GetFolder(chatId), true);
        }
    }

    public string? Find(Guid chatId, Guid fileId)
    {
        string path = GetPath(chatId, fileId);
        return File.Exists(path) ? path : null;
    }

    private static string GetFolder(Guid chatId)
    {
        return Path.Combine("/storage", chatId.ToString());
    }

    private static string GetPath(Guid chatId, Guid fileId)
    {
        return Path.Combine(GetFolder(chatId), $"{fileId}.docx");
    }
}