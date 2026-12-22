namespace VolgaAsk.Application.Ports.Knowledge;

public interface IPortalPdfClient
{
    Task<Stream> OpenPortalPreviewAsync(string url, CancellationToken cancellationToken);

    Task<string> DownloadAndStorePdfAsync(Guid id, string url, CancellationToken cancellationToken);
}