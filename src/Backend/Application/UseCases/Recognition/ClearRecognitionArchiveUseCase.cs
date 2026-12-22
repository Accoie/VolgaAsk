using VolgaAsk.Domain.Repositories;

namespace VolgaAsk.Application.UseCases.Recognition;

public sealed class ClearRecognitionArchiveUseCase(IRecognitionRepository recognitionRepository)
{
    public Task ExecuteAsync(Guid ownerId, CancellationToken cancellationToken)
    {
        return recognitionRepository.ClearRecognitionArchiveAsync(ownerId, cancellationToken);
    }
}