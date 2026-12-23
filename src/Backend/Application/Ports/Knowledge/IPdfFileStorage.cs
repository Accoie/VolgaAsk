namespace VolgaAsk.Application.Ports.Knowledge;

public interface IPdfFileStorage
{
    IEnumerable<Guid> EnumerateOriginalsOlderThan(DateTime cutoff);

    Stream OpenPdf(Guid id);

    string GetDownloadFileName(string filename);

    Task<string> SavePdfAndComputeChecksumAsync(Guid id, Stream pdf, CancellationToken cancellationToken);

    string? FindFilePath(Guid id);

    string GetMetadataFileName(string filename);

    void DeletePdf(Guid id);
}