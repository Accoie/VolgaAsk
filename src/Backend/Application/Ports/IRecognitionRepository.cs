namespace VolgaAsk;

public interface IRecognitionRepository
{
    Task<TemplateVersion[]> ListVersionsAsync(Guid owner, CancellationToken cancellationToken);

    Task<(List<RecognitionSummary> Rows, int Total)> SearchAsync(
        Guid owner, ArchivePage page, List<ArchiveTemplate> templates, CancellationToken cancellationToken);

    Task<int> CountAsync(Guid owner, CancellationToken cancellationToken);

    Task<Dictionary<Guid, string?>> ReadApplicantsAsync(Guid owner, Dictionary<Guid, string> keys, CancellationToken cancellationToken);

    Task<List<ArchiveHeader>> ListAsync(Guid owner, ArchivePage page, CancellationToken cancellationToken);

    Task<ArchiveEntry?> FindAsync(Guid owner, Guid id, CancellationToken cancellationToken);

    Task<OriginalFile?> FindSourceAsync(Guid owner, Guid id, CancellationToken cancellationToken);

    Task<bool> DeleteAsync(Guid owner, Guid id, CancellationToken cancellationToken);

    Task ClearAsync(Guid owner, CancellationToken cancellationToken);

    Task<bool> TrySaveAsync(RecognitionSubmission submission, CancellationToken cancellationToken);
}