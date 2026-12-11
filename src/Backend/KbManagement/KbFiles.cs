using System.Net;
using System.Security.Cryptography;

namespace VolgaAsk;

public sealed class KbFiles(IConfiguration configuration)
{
    private string Root => configuration["KB_ROOT"] ?? "/storage/kb";

    public const int MaxPdfBytes = 48 * 1024 * 1024;
    private const int CopyBufferBytes = 64 * 1024;
    private const int MaxPortalRequests = 5;
    private const string InvalidPortalAddress = "Некорректный адрес портала.";
    private const string OutsideUniversityPortal = "Адрес загрузки находится за пределами портала университета.";
    private const string PortalRedirectLimit = "Превышено число перенаправлений портала.";
    private const string IncompletePdf = "Портал вернул неполный файл PDF.";
    private const string OversizedPdf = "Слишком большой файл PDF.";
    private const string EmptyPdf = "Получен пустой файл PDF.";
    private static readonly TimeSpan PortalDownloadTimeout = TimeSpan.FromMinutes(2);

    public static string RelativePath(Guid id) => $"raw/{id:D}.pdf";

    public string Original(Guid id) => Path.Combine(Root, RelativePath(id));

    public async Task<string> Download(Guid id, string url, HttpClient client, CancellationToken ct)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(PortalDownloadTimeout);
        if (!Uri.TryCreate(url, UriKind.Absolute, out var address))
            throw new HttpRequestException(InvalidPortalAddress);

        for (var attempt = 0; attempt < MaxPortalRequests; attempt++)
        {
            ValidatePortalAddress(address);
            using var response = await client.GetAsync(address, HttpCompletionOption.ResponseHeadersRead, timeout.Token);
            var isRedirect = response.StatusCode is HttpStatusCode.MovedPermanently or HttpStatusCode.Found
                or HttpStatusCode.SeeOther or HttpStatusCode.TemporaryRedirect or HttpStatusCode.PermanentRedirect;
            if (isRedirect && response.Headers.Location is { } location)
            {
                if (!Uri.TryCreate(address, location, out address)) throw new HttpRequestException(InvalidPortalAddress);
                continue;
            }
            response.EnsureSuccessStatusCode();
            if (response.StatusCode == HttpStatusCode.PartialContent) throw new HttpRequestException(IncompletePdf);
            await using var pdf = await response.Content.ReadAsStreamAsync(timeout.Token);
            return await Save(id, pdf, timeout.Token);
        }
        throw new HttpRequestException(PortalRedirectLimit);
    }

    public async Task<string> Save(Guid id, Stream pdf, CancellationToken ct)
    {
        var path = Original(id);
        Directory.CreateDirectory(Path.Combine(Root, "raw"));
        var created = false;
        try
        {
            await using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write, FileShare.None,
                CopyBufferBytes, FileOptions.Asynchronous);
            created = true;
            using var checksum = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            var buffer = new byte[CopyBufferBytes];
            var size = 0;
            int bytesRead;
            while ((bytesRead = await pdf.ReadAsync(buffer, ct)) != 0)
            {
                size += bytesRead;
                if (size > MaxPdfBytes) throw new InvalidDataException(OversizedPdf);
                await file.WriteAsync(buffer.AsMemory(0, bytesRead), ct);
                checksum.AppendData(buffer, 0, bytesRead);
            }
            if (size == 0) throw new InvalidDataException(EmptyPdf);
            return Convert.ToHexString(checksum.GetHashAndReset()).ToLowerInvariant();
        }
        catch
        {
            if (created) File.Delete(path);
            throw;
        }
    }

    public IEnumerable<Guid> OldOriginals(DateTime cutoff)
    {
        var directory = new DirectoryInfo(Path.Combine(Root, "raw"));
        if (!directory.Exists) yield break;
        foreach (var file in directory.EnumerateFiles("*.pdf"))
            if (file.LastWriteTimeUtc < cutoff && Guid.TryParseExact(Path.GetFileNameWithoutExtension(file.Name), "D", out var id))
                yield return id;
    }

    private static void ValidatePortalAddress(Uri address)
    {
        var host = address.IdnHost;
        var universityHost = host == "volgatech.net" || host.EndsWith(".volgatech.net", StringComparison.Ordinal);
        if (!universityHost || address.Scheme != Uri.UriSchemeHttps || !address.IsDefaultPort || address.UserInfo.Length != 0)
            throw new HttpRequestException(OutsideUniversityPortal);
    }
}
