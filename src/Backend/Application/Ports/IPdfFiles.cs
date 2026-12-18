namespace VolgaAsk;

public interface IPdfFiles
{
    const int MaxPdfBytes = 48 * 1024 * 1024;

    Stream Open(Guid id);

    string GetDownloadName(string filename);

    Task<string> SaveAsync(Guid id, Stream pdf, CancellationToken cancellationToken);

    string? Find(Guid id);

    string GetMetadataFilename(string filename);

    void Delete(Guid id);
}