namespace VolgaAsk.Application.Ports.Knowledge;

public interface IPdfFileStorage
{
    const int MaxPdfSizeBytes = 48 * 1024 * 1024;

    IEnumerable<Guid> EnumerateOriginalsOlderThan(DateTime cutoff);

    Stream OpenPdf(Guid id);

    string GetDownloadFileName(string filename);

    Task<string> SavePdfAndComputeChecksumAsync(Guid id, Stream pdf, CancellationToken cancellationToken);

    string? FindFilePath(Guid id);

    string GetMetadataFileName(string filename);

    void DeletePdf(Guid id);
}