using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Chats;

public interface IChatIntentClassifier
{
    Task<IntentDecision> ClassifyAsync(IntentRequest request, CancellationToken cancellationToken);
}