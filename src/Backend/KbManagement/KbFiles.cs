using System.Globalization;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace VolgaAsk;

public sealed class KbFiles(IConfiguration configuration)
{
    private string Root => configuration["KB_ROOT"] ?? "/storage/kb";

    public const int MaxPdfBytes = 48 * 1024 * 1024;
    private const int CopyBufferBytes = 64 * 1024;
    private const int MaxPortalRequests = 5;
    private const int MaxDownloadStemBytes = 240;
    private const string InvalidFilenameCharacters = "<>:\"/\\|?*";
    private const string DefaultPdfFilename = "document.pdf";
    private const string InvalidPortalAddress = "Некорректный адрес портала.";
    private const string OutsideUniversityPortal = "Адрес загрузки находится за пределами портала университета.";
    private const string PortalRedirectLimit = "Превышено число перенаправлений портала.";
    private const string IncompletePdf = "Портал вернул неполный файл PDF.";
    private const string OversizedPdf = "Слишком большой файл PDF.";
    private const string EmptyPdf = "Получен пустой файл PDF.";
    private const string InvalidPdf = "Портал вернул файл, который не является PDF.";
    private static readonly Regex InvalidPercentEscape = new(@"%(?![0-9A-Fa-f]{2})", RegexOptions.Compiled);
    private static readonly Regex ReservedDeviceName = new(
        @"^(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])$", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
    private static readonly TimeSpan PortalDownloadTimeout = TimeSpan.FromMinutes(2);

    public static string RelativePath(Guid id) => $"raw/{id:D}.pdf";

    public string Original(Guid id) => Path.Combine(Root, RelativePath(id));

    public static string FilenameMetadata(string originalName)
    {
        var basename = originalName[(originalName.LastIndexOfAny(['/', '\\']) + 1)..].Trim();
        var sanitized = string.Concat(basename.Select(character =>
            char.IsControl(character) || char.GetUnicodeCategory(character) == UnicodeCategory.Format ||
            InvalidFilenameCharacters.Contains(character) ? '_' : character)).TrimEnd('.', ' ');
        return sanitized.Length == 0 ? DefaultPdfFilename : sanitized;
    }

    public static string DownloadFilename(string originalName)
    {
        var name = FilenameMetadata(originalName);
        var stem = name.EndsWith(".pdf", StringComparison.OrdinalIgnoreCase) ? name[..^4] : name;
        var boundedStem = new StringBuilder();
        var bytesRemaining = MaxDownloadStemBytes;
        foreach (var rune in stem.EnumerateRunes())
        {
            if (rune.Utf8SequenceLength > bytesRemaining) break;
            boundedStem.Append(rune.ToString());
            bytesRemaining -= rune.Utf8SequenceLength;
        }
        var downloadStem = boundedStem.ToString().TrimEnd('.', ' ');
        var deviceName = downloadStem.Split('.', 2)[0].TrimEnd();
        return downloadStem.Length == 0 || ReservedDeviceName.IsMatch(deviceName)
            ? DefaultPdfFilename : downloadStem + ".pdf";
    }

    public Task<string> Download(Guid id, string url, HttpClient client, CancellationToken ct) =>
        ReadPortalPdf(url, client, (pdf, token) => Save(id, pdf, token), ct);

    public Task<Stream> DownloadPreview(string url, HttpClient client, CancellationToken ct) =>
        ReadPortalPdf(url, client, ReadPreview, ct);

    private static async Task<TResult> ReadPortalPdf<TResult>(string url, HttpClient client,
        Func<Stream, CancellationToken, Task<TResult>> readPdf, CancellationToken ct)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(PortalDownloadTimeout);
        if (!Uri.TryCreate(InvalidPercentEscape.Replace(url, "%25"), UriKind.Absolute, out var address))
            throw new HttpRequestException(InvalidPortalAddress);

        for (var attempt = 0; attempt < MaxPortalRequests; attempt++)
        {
            ValidatePortalAddress(address);
            using var response = await client.GetAsync(address, HttpCompletionOption.ResponseHeadersRead, timeout.Token);
            var isRedirect = response.StatusCode is HttpStatusCode.MovedPermanently or HttpStatusCode.Found
                or HttpStatusCode.SeeOther or HttpStatusCode.TemporaryRedirect or HttpStatusCode.PermanentRedirect;
            if (isRedirect && response.Headers.Location is { } location)
            {
                if (!Uri.TryCreate(address, InvalidPercentEscape.Replace(location.OriginalString, "%25"), out address))
                    throw new HttpRequestException(InvalidPortalAddress);
                continue;
            }
            response.EnsureSuccessStatusCode();
            if (response.StatusCode == HttpStatusCode.PartialContent) throw new HttpRequestException(IncompletePdf);
            await using var pdf = await response.Content.ReadAsStreamAsync(timeout.Token);
            return await readPdf(pdf, timeout.Token);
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
            await CopyPdf(pdf, file, ct, checksum);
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

    private static async Task<Stream> ReadPreview(Stream pdf, CancellationToken ct)
    {
        var preview = new MemoryStream();
        try
        {
            await CopyPdf(pdf, preview, ct);
            if (!preview.GetBuffer().AsSpan(0, (int)preview.Length).StartsWith("%PDF-"u8))
                throw new InvalidDataException(InvalidPdf);
            preview.Position = 0;
            return preview;
        }
        catch
        {
            await preview.DisposeAsync();
            throw;
        }
    }

    private static async Task CopyPdf(Stream pdf, Stream output, CancellationToken ct, IncrementalHash? checksum = null)
    {
        var buffer = new byte[CopyBufferBytes];
        var size = 0;
        int bytesRead;
        while ((bytesRead = await pdf.ReadAsync(buffer, ct)) != 0)
        {
            size += bytesRead;
            if (size > MaxPdfBytes) throw new InvalidDataException(OversizedPdf);
            await output.WriteAsync(buffer.AsMemory(0, bytesRead), ct);
            checksum?.AppendData(buffer, 0, bytesRead);
        }
        if (size == 0) throw new InvalidDataException(EmptyPdf);
    }

    private static void ValidatePortalAddress(Uri address)
    {
        var host = address.IdnHost;
        var universityHost = host == "volgatech.net" || host.EndsWith(".volgatech.net", StringComparison.Ordinal);
        var invalidCharacters = address.OriginalString.Contains('\\') || address.OriginalString.Any(char.IsControl);
        if (!universityHost || address.Scheme != Uri.UriSchemeHttps || !address.IsDefaultPort ||
            address.UserInfo.Length != 0 || invalidCharacters)
            throw new HttpRequestException(OutsideUniversityPortal);
    }
}
