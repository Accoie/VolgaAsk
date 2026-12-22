using VolgaAsk.Application.Ports.Documents;

namespace VolgaAsk.Infrastructure.Storage;

public sealed class GeneratedDocumentStorage(IConfiguration configuration, ILogger<GeneratedDocumentStorage> logger) : IGeneratedDocumentStorage
{
    private readonly string _documentsRoot = configuration["Storage:DocumentsRoot"] ?? throw new InvalidOperationException("Set Storage:DocumentsRoot.");

    public async Task SaveDocumentAsync(Guid chatId, Guid fileId, byte[] content, CancellationToken cancellationToken)
    {
        Directory.CreateDirectory(GetChatDirectory(chatId));
        await File.WriteAllBytesAsync(GetDocumentPath(chatId, fileId), content, cancellationToken);
    }

    public void DeleteDocument(Guid chatId, Guid fileId)
    {
        try
        {
            File.Delete(GetDocumentPath(chatId, fileId));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            logger.LogWarning(error, "Удаление файла {FileId} отложено", fileId);
        }
    }

    public void DeleteChatFiles(Guid chatId)
    {
        DirectoryInfo folder = new(GetChatDirectory(chatId));
        try
        {
            if (!folder.Exists || folder.Attributes.HasFlag(FileAttributes.ReparsePoint))
            {
                return;
            }

            foreach (Guid fileId in EnumerateChatFiles(folder, DateTime.MaxValue))
            {
                DeleteDocument(chatId, fileId);
            }

            if (!folder.EnumerateFileSystemInfos().Any())
            {
                folder.Delete();
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            logger.LogWarning(error, "Очистка каталога {ChatId} отложена", chatId);
        }
    }

    public string? FindFilePath(Guid chatId, Guid fileId)
    {
        string path = GetDocumentPath(chatId, fileId);
        return File.Exists(path) ? path : null;
    }

    public IEnumerable<(Guid ChatId, Guid FileId)> EnumerateDocumentsOlderThan(DateTime cutoff)
    {
        DirectoryInfo storage = new(_documentsRoot);
        if (!storage.Exists)
        {
            yield break;
        }

        foreach (DirectoryInfo folder in storage.EnumerateDirectories())
        {
            if (!Guid.TryParseExact(folder.Name, "D", out Guid chatId) || folder.Attributes.HasFlag(FileAttributes.ReparsePoint))
            {
                continue;
            }

            foreach (Guid fileId in EnumerateChatFiles(folder, cutoff))
            {
                yield return (chatId, fileId);
            }
        }
    }

    private static IEnumerable<Guid> EnumerateChatFiles(DirectoryInfo folder, DateTime cutoff)
    {
        foreach (FileInfo file in folder.EnumerateFiles("*.docx"))
        {
            if (file.LastWriteTimeUtc >= cutoff || file.Attributes.HasFlag(FileAttributes.ReparsePoint))
            {
                continue;
            }

            if (Guid.TryParseExact(Path.GetFileNameWithoutExtension(file.Name), "D", out Guid id))
            {
                yield return id;
            }
        }
    }

    private string GetChatDirectory(Guid chatId)
    {
        return Path.Combine(_documentsRoot, chatId.ToString());
    }

    private string GetDocumentPath(Guid chatId, Guid fileId)
    {
        return Path.Combine(GetChatDirectory(chatId), $"{fileId}.docx");
    }
}