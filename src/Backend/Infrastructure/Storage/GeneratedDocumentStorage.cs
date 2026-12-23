using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;

namespace VolgaAsk.Infrastructure.Storage;

public sealed class GeneratedDocumentStorage(IConfiguration configuration, ILogger<GeneratedDocumentStorage> logger) : IGeneratedDocumentStorage
{
    private readonly string _documentsRoot = configuration["Storage:DocumentsRoot"] ?? throw new InvalidOperationException("Set Storage:DocumentsRoot.");

    public async Task SaveDocumentAsync(ChatFileKey key, byte[] content, CancellationToken cancellationToken)
    {
        Directory.CreateDirectory(GetChatDirectory(key.ChatId));
        await File.WriteAllBytesAsync(GetDocumentPath(key), content, cancellationToken);
    }

    public void DeleteDocument(ChatFileKey key)
    {
        try
        {
            File.Delete(GetDocumentPath(key));
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            logger.LogWarning(error, "Удаление файла {FileId} отложено", key.FileId);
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
                DeleteDocument(new ChatFileKey(chatId, fileId));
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

    public string? FindFilePath(ChatFileKey key)
    {
        string path = GetDocumentPath(key);
        return File.Exists(path) ? path : null;
    }

    public IEnumerable<ChatFileKey> EnumerateDocumentsOlderThan(DateTime cutoff)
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
                yield return new ChatFileKey(chatId, fileId);
            }
        }
    }

    private static IEnumerable<Guid> EnumerateChatFiles(DirectoryInfo folder, DateTime cutoff)
    {
        foreach (FileInfo file in folder.EnumerateFiles("*" + DocumentUploadRules.DocxExtension))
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

    private string GetDocumentPath(ChatFileKey key)
    {
        return Path.Combine(GetChatDirectory(key.ChatId), key.FileId + DocumentUploadRules.DocxExtension);
    }
}