namespace VolgaAsk.Infrastructure.Storage;

public sealed class GeneratedDocumentStorage(IConfiguration config, ILogger<GeneratedDocumentStorage> logger) : IDocumentFiles
{
    private readonly string root = config["Storage:DocumentsRoot"] ?? throw new InvalidOperationException("Set Storage:DocumentsRoot.");

    public async Task SaveAsync(Guid chatId, Guid fileId, byte[] content, CancellationToken cancellationToken)
    {
        Directory.CreateDirectory(GetFolder(chatId));
        await File.WriteAllBytesAsync(GetPath(chatId, fileId), content, cancellationToken);
    }

    public void Delete(Guid chatId, Guid fileId)
    {
        try
        {
            File.Delete(GetPath(chatId, fileId));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            logger.LogWarning(error, "Удаление файла {FileId} отложено", fileId);
        }
    }

    public void Clear(Guid chatId)
    {
        DirectoryInfo folder = new(GetFolder(chatId));
        try
        {
            if (!folder.Exists || folder.Attributes.HasFlag(FileAttributes.ReparsePoint))
            {
                return;
            }

            foreach (Guid fileId in EnumerateFiles(folder, DateTime.MaxValue))
            {
                Delete(chatId, fileId);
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

    public string? Find(Guid chatId, Guid fileId)
    {
        string path = GetPath(chatId, fileId);
        return File.Exists(path) ? path : null;
    }

    internal IEnumerable<(Guid ChatId, Guid FileId)> EnumerateDocuments(DateTime cutoff)
    {
        DirectoryInfo storage = new(root);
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

            foreach (Guid fileId in EnumerateFiles(folder, cutoff))
            {
                yield return (chatId, fileId);
            }
        }
    }

    private static IEnumerable<Guid> EnumerateFiles(DirectoryInfo folder, DateTime cutoff)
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

    private string GetFolder(Guid chatId)
    {
        return Path.Combine(root, chatId.ToString());
    }

    private string GetPath(Guid chatId, Guid fileId)
    {
        return Path.Combine(GetFolder(chatId), $"{fileId}.docx");
    }
}