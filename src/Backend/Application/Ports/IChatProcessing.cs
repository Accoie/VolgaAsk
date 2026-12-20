namespace VolgaAsk;

public interface IChatProcessing
{
    Task<ChatOutcome> AcquireAsync(ChatProcessingLock processingLock, CancellationToken cancellationToken);

    Task<ChatSnapshot> LoadAsync(ChatProcessingLock processingLock, bool checkPreviousFile, CancellationToken cancellationToken);

    Task ReleaseAsync(ChatProcessingLock processingLock);
}