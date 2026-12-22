using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Domain.Entities;

namespace VolgaAsk.Application.Ports.Recognition;

public interface IRecognitionReadRepository
{
    Task<TemplateVersion[]> ListTemplateVersionsAsync(Guid ownerId, CancellationToken cancellationToken);

    Task<(List<RecognitionSummary> Rows, int Total)> SearchRecognitionsAsync(
        Guid ownerId, RecognitionSearchCriteria criteria, List<RecognitionTemplateSummary> templates, CancellationToken cancellationToken);

    Task<int> CountRecognitionsAsync(Guid ownerId, CancellationToken cancellationToken);

    Task<Dictionary<Guid, string?>> ReadApplicantNamesAsync(Guid ownerId, Dictionary<Guid, string> keys, CancellationToken cancellationToken);

    Task<List<RecognitionArchiveHeader>> ListRecognitionHeadersAsync(Guid ownerId, RecognitionSearchCriteria criteria, CancellationToken cancellationToken);

    Task<RecognitionArchiveEntry?> FindArchiveEntryAsync(Guid ownerId, Guid id, CancellationToken cancellationToken);

    Task<OriginalFile?> FindOriginalFileAsync(Guid ownerId, Guid id, CancellationToken cancellationToken);
}