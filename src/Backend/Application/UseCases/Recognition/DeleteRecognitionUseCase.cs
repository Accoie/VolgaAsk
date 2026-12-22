using VolgaAsk.Domain.Repositories;

namespace VolgaAsk.Application.UseCases.Recognition;

public sealed class DeleteRecognitionUseCase(IRecognitionRepository recognitionRepository)
{
    public Task<bool> ExecuteAsync(Guid ownerId, Guid id, CancellationToken cancellationToken)
    {
        return recognitionRepository.DeleteRecognitionAsync(ownerId, id, cancellationToken);
    }
}