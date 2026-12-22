using System.Net;
using System.Text.RegularExpressions;

using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Infrastructure.Storage;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class PortalPdfClient(IHttpClientFactory clients, IPdfFileStorage files) : IPortalPdfClient
{
    public const string PortalClient = "kb-portal";
    private const int MaxPortalRequests = 5;
    private static readonly Regex s_invalidPercentEscape = new(@"%(?![0-9A-Fa-f]{2})", RegexOptions.Compiled);
    private static readonly TimeSpan s_portalDownloadTimeout = TimeSpan.FromMinutes(2);

    public async Task<string> DownloadAndStorePdfAsync(Guid id, string url, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient(PortalClient);
        return await ReadPortalPdfAsync(url, client, (pdf, token) => files.SavePdfAndComputeChecksumAsync(id, pdf, token), cancellationToken);
    }

    public async Task<Stream> OpenPortalPreviewAsync(string url, CancellationToken cancellationToken)
    {
        using HttpClient client = clients.CreateClient(PortalClient);
        return await ReadPortalPdfAsync(url, client, ReadPreviewAsync, cancellationToken);
    }

    private static async Task<TResult> ReadPortalPdfAsync<TResult>(
        string url,
        HttpClient client,
        Func<Stream, CancellationToken, Task<TResult>> readPdf,
        CancellationToken cancellationToken)
    {
        using CancellationTokenSource timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(s_portalDownloadTimeout);
        Uri address = ParsePortalAddress(url);
        for (int attempt = 0; attempt < MaxPortalRequests; attempt++)
        {
            ValidatePortalAddress(address);
            using HttpResponseMessage response = await client.GetAsync(address, HttpCompletionOption.ResponseHeadersRead, timeout.Token);
            if (GetRedirectLocation(response) is Uri location)
            {
                address = ParsePortalAddress(location.OriginalString, address);
                continue;
            }

            EnsureDownloadComplete(response);
            await using Stream pdf = await response.Content.ReadAsStreamAsync(timeout.Token);
            return await readPdf(pdf, timeout.Token);
        }

        throw new HttpRequestException("Превышено число перенаправлений портала.");
    }

    private static Uri ParsePortalAddress(string url, Uri? origin = null)
    {
        string normalized = s_invalidPercentEscape.Replace(url, "%25");
        if (origin == null)
        {
            if (Uri.TryCreate(normalized, UriKind.Absolute, out Uri? address))
            {
                return address;
            }

            throw new HttpRequestException("Некорректный адрес портала.");
        }

        if (!Uri.TryCreate(origin, normalized, out Uri? redirect))
        {
            throw new HttpRequestException("Некорректный адрес перенаправления портала.");
        }

        return redirect;
    }

    private static Uri? GetRedirectLocation(HttpResponseMessage response)
    {
        bool isRedirect = response.StatusCode is HttpStatusCode.MovedPermanently or HttpStatusCode.Found
            or HttpStatusCode.SeeOther or HttpStatusCode.TemporaryRedirect or HttpStatusCode.PermanentRedirect;
        return isRedirect ? response.Headers.Location : null;
    }

    private static void EnsureDownloadComplete(HttpResponseMessage response)
    {
        response.EnsureSuccessStatusCode();
        if (response.StatusCode == HttpStatusCode.PartialContent)
        {
            throw new HttpRequestException("Портал вернул неполный файл PDF.");
        }
    }

    private static async Task<Stream> ReadPreviewAsync(Stream pdf, CancellationToken cancellationToken)
    {
        MemoryStream preview = new MemoryStream();
        try
        {
            await PdfStreamCopier.CopyWithSizeLimitAsync(pdf, preview, cancellationToken);
            if (!preview.GetBuffer().AsSpan(0, (int)preview.Length).StartsWith("%PDF-"u8))
            {
                throw new InvalidDataException("Портал вернул файл, который не является PDF.");
            }

            preview.Position = 0;
            return preview;
        }
        catch
        {
            await preview.DisposeAsync();
            throw;
        }
    }

    private static void ValidatePortalAddress(Uri address)
    {
        string host = address.IdnHost;
        bool isUniversityHost = host == "volgatech.net" || host.EndsWith(".volgatech.net", StringComparison.Ordinal);
        bool hasInvalidCharacters = address.OriginalString.Contains('\\') || address.OriginalString.Any(char.IsControl);
        bool isSecureEndpoint = address.Scheme == Uri.UriSchemeHttps && address.IsDefaultPort && address.UserInfo.Length == 0;
        if (!isUniversityHost || !isSecureEndpoint || hasInvalidCharacters)
        {
            throw new HttpRequestException("Адрес загрузки находится за пределами портала университета.");
        }
    }
}