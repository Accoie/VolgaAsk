using System.Security.Cryptography;

using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Infrastructure.Options;

namespace VolgaAsk.Infrastructure.Storage;

public sealed class PdfFileStorage(IOptions<StorageOptions> settings) : IPdfFileStorage
{
    private string Root => settings.Value.KnowledgeRoot;

    private string UploadDirectory => Path.Combine(Root, "uploads");

    public string? FindFilePath(Guid id)
    {
        string upload = GetUploadPath(id);
        if (File.Exists(upload))
        {
            return upload;
        }

        string original = Path.Combine(Root, "raw", $"{id:D}{DocumentUploadRules.PdfExtension}");
        return File.Exists(original) ? original : null;
    }

    public string GetMetadataFileName(string filename)
    {
        return PdfFileNameSanitizer.SanitizeForMetadata(filename);
    }

    public void DeletePdf(Guid id)
    {
        File.Delete(GetUploadPath(id));
    }

    public Stream OpenPdf(Guid id)
    {
        return OpenForReading(FindFilePath(id));
    }

    public string GetDownloadFileName(string filename)
    {
        return PdfFileNameSanitizer.SanitizeForDownload(filename);
    }

    public async Task<string> SavePdfAndComputeChecksumAsync(Guid id, Stream pdf, CancellationToken cancellationToken)
    {
        string path = GetUploadPath(id);
        Directory.CreateDirectory(UploadDirectory);
        bool wasFileCreated = false;
        try
        {
            await using FileStream file = new(
                path,
                FileMode.CreateNew,
                FileAccess.Write,
                FileShare.None,
                PdfStreamCopier.CopyBufferSizeBytes,
                FileOptions.Asynchronous);
            wasFileCreated = true;
            using IncrementalHash checksum = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            await PdfStreamCopier.CopyWithSizeLimitAsync(pdf, file, cancellationToken, checksum);
            return Convert.ToHexString(checksum.GetHashAndReset()).ToLowerInvariant();
        }
        catch
        {
            if (wasFileCreated)
            {
                File.Delete(path);
            }

            throw;
        }
    }

    public IEnumerable<Guid> EnumerateOriginalsOlderThan(DateTime cutoff)
    {
        DirectoryInfo directory = new DirectoryInfo(UploadDirectory);
        if (!directory.Exists)
        {
            yield break;
        }

        foreach (FileInfo file in directory.EnumerateFiles("*" + DocumentUploadRules.PdfExtension))
        {
            if (file.LastWriteTimeUtc < cutoff && Guid.TryParseExact(Path.GetFileNameWithoutExtension(file.Name), "D", out Guid id))
            {
                yield return id;
            }
        }
    }

    private string GetUploadPath(Guid id)
    {
        return Path.Combine(UploadDirectory, $"{id:D}{DocumentUploadRules.PdfExtension}");
    }

    private static FileStream OpenForReading(string? path)
    {
        if (path is null)
        {
            throw new FileNotFoundException("Локальная копия PDF недоступна.");
        }

        return new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete);
    }
}