using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Recognition;

namespace VolgaAsk.Application.UseCases.Recognition;

public sealed class ConfirmRecognitionUseCase(
    IRecognitionRepository recognitionRepository,
    IRecognitionFieldValidator fieldValidator)
{
    public async Task<RecognitionConfirmationResult> ExecuteAsync(RecognitionSubmission request, CancellationToken cancellationToken)
    {
        FieldValidationResult validated = await fieldValidator.ValidateFieldsAsync(request.Fields, cancellationToken);
        if (validated.Errors.Count > 0)
        {
            return new(false, validated.Errors);
        }

        RecognitionFields fields = request.Fields with { Values = validated.Values };
        bool wasSaved = await recognitionRepository.TrySaveRecognitionAsync(request with { Fields = fields }, cancellationToken);
        return new RecognitionConfirmationResult(wasSaved);
    }
}