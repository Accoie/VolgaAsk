namespace VolgaAsk;

public interface IIntentClassifier
{
    Task<IntentDecision> ClassifyAsync(IntentRequest request, CancellationToken cancellationToken);
}