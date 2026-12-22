using System.Security.Cryptography;

using VolgaAsk.Application.Ports.Knowledge;

namespace VolgaAsk.Infrastructure.Storage;

public sealed class PdfFileStorage(IConfiguration configuration) : IPdfFileStorage
{
    private string Root => configuration["KB_ROOT"] ?? "/storage/kb";

    public static string GetRelativePath(Guid id)
    {
        return $"raw/{id:D}.pdf";
    }

    public string GetOriginalPath(Guid id)
    {
        return Path.Combine(Root, GetRelativePath(id));
    }

    public string? FindFilePath(Guid id)
    {
        return File.Exists(GetOriginalPath(id)) ? GetOriginalPath(id) : null;
    }

    public string GetMetadataFileName(string filename)
    {
        return PdfFileNameSanitizer.SanitizeForMetadata(filename);
    }

    public void DeletePdf(Guid id)
    {
        File.Delete(GetOriginalPath(id));
    }

    public Stream OpenPdf(Guid id)
    {
        return new FileStream(GetOriginalPath(id), FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete);
    }

    public string GetDownloadFileName(string filename)
    {
        return PdfFileNameSanitizer.SanitizeForDownload(filename);
    }

    public async Task<string> SavePdfAndComputeChecksumAsync(Guid id, Stream pdf, CancellationToken cancellationToken)
    {
        string path = GetOriginalPath(id);
        Directory.CreateDirectory(Path.Combine(Root, "raw"));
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
        DirectoryInfo directory = new DirectoryInfo(Path.Combine(Root, "raw"));
        if (!directory.Exists)
        {
            yield break;
        }

        foreach (FileInfo file in directory.EnumerateFiles("*.pdf"))
        {
            if (file.LastWriteTimeUtc < cutoff && Guid.TryParseExact(Path.GetFileNameWithoutExtension(file.Name), "D", out Guid id))
            {
                yield return id;
            }
        }
    }
}