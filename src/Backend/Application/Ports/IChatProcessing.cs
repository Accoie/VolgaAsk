namespace VolgaAsk;

public interface IChatProcessing
{
    Task<ChatOutcome> AcquireAsync(ChatLease lease, CancellationToken cancellationToken);

    Task<ChatSnapshot> LoadAsync(ChatLease lease, bool checkPreviousFile, CancellationToken cancellationToken);

    Task ReleaseAsync(ChatLease lease);
}