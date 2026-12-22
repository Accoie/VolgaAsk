using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Domain.ValueObjects.Recognition;

namespace VolgaAsk.Application.Ports.Recognition;

public interface IRecognitionFieldValidator
{
    Task<FieldValidationResult> ValidateFieldsAsync(RecognitionFields input, CancellationToken cancellationToken);
}