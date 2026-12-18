namespace VolgaAsk;

public interface IFieldValidator
{
    Task<CheckedFields> ValidateAsync(RecognitionFields input, CancellationToken cancellationToken);
}