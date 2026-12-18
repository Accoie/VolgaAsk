namespace VolgaAsk;

public interface IPortalDocuments
{
    Task<Stream> PreviewAsync(string url, CancellationToken cancellationToken);

    Task<string> DownloadAsync(Guid id, string url, CancellationToken cancellationToken);
}