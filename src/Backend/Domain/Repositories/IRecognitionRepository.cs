using VolgaAsk.Domain.ValueObjects.Recognition;

namespace VolgaAsk.Domain.Repositories;

public interface IRecognitionRepository
{
    Task<bool> DeleteRecognitionAsync(Guid ownerId, Guid id, CancellationToken cancellationToken);

    Task ClearRecognitionArchiveAsync(Guid ownerId, CancellationToken cancellationToken);

    Task<bool> TrySaveRecognitionAsync(RecognitionSubmission submission, CancellationToken cancellationToken);
}