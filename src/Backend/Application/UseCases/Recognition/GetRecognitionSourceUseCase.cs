using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Domain.Entities;

namespace VolgaAsk.Application.UseCases.Recognition;

public sealed class GetRecognitionSourceUseCase(IRecognitionReadRepository recognitionReadRepository)
{
    public Task<OriginalFile?> ExecuteAsync(Guid ownerId, Guid id, CancellationToken cancellationToken)
    {
        return recognitionReadRepository.FindOriginalFileAsync(ownerId, id, cancellationToken);
    }
}