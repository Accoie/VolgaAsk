using System.Security.Cryptography;

namespace VolgaAsk.Infrastructure.Storage;

public sealed class PdfFileStorage(IConfiguration configuration) : IPdfFiles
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

    public string? Find(Guid id)
    {
        return File.Exists(GetOriginalPath(id)) ? GetOriginalPath(id) : null;
    }

    public string GetMetadataFilename(string filename)
    {
        return PdfFilename.SanitizeForMetadata(filename);
    }

    public void Delete(Guid id)
    {
        File.Delete(GetOriginalPath(id));
    }

    public Stream Open(Guid id)
    {
        return new FileStream(GetOriginalPath(id), FileMode.Open, FileAccess.Read, FileShare.Read | FileShare.Delete);
    }

    public string GetDownloadName(string filename)
    {
        return PdfFilename.SanitizeForDownload(filename);
    }

    public async Task<string> SaveAsync(Guid id, Stream pdf, CancellationToken cancellationToken)
    {
        string path = GetOriginalPath(id);
        Directory.CreateDirectory(Path.Combine(Root, "raw"));
        bool created = false;
        try
        {
            await using FileStream file = new(
                path,
                FileMode.CreateNew,
                FileAccess.Write,
                FileShare.None,
                PdfStream.CopyBufferBytes,
                FileOptions.Asynchronous);
            created = true;
            using IncrementalHash checksum = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            await PdfStream.CopyAsync(pdf, file, cancellationToken, checksum);
            return Convert.ToHexString(checksum.GetHashAndReset()).ToLowerInvariant();
        }
        catch
        {
            if (created)
            {
                File.Delete(path);
            }

            throw;
        }
    }

    public IEnumerable<Guid> EnumerateOldOriginals(DateTime cutoff)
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