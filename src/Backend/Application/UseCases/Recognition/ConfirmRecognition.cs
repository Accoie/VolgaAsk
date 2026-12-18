namespace VolgaAsk;

public sealed class ConfirmRecognition(IRecognitionRepository store, IFieldValidator validator)
{
    public async Task<ConfirmationResult> SaveAsync(RecognitionSubmission request, CancellationToken cancellationToken)
    {
        CheckedFields validated = await validator.ValidateAsync(request.Fields, cancellationToken);
        if (validated.Errors.Count > 0)
        {
            return new(false, validated.Errors);
        }

        RecognitionFields fields = request.Fields with { Values = validated.Values };
        bool saved = await store.TrySaveAsync(request with { Fields = fields }, cancellationToken);
        return new ConfirmationResult(saved);
    }
}