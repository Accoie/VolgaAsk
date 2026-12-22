namespace VolgaAsk;

public interface IChatProcessing
{
    Task<ChatOutcome> AcquireAsync(ChatProcessingLock processingLock, CancellationToken cancellationToken);

    Task<ChatSnapshot> LoadAsync(ChatProcessingLock processingLock, CancellationToken cancellationToken);

    Task ReleaseAsync(ChatProcessingLock processingLock);
}