namespace VolgaAsk;

public interface IChatHistory
{
    Task<List<ChatInfo>> ListAsync(Guid owner, ListWindow window, CancellationToken cancellationToken);

    Task AddAsync(Chat chat, CancellationToken cancellationToken);

    Task<HistoryPage?> FindHistoryAsync(ChatKey key, HistoryWindow page, CancellationToken cancellationToken);

    Task<ChatOutcome> DeleteAsync(ChatKey key, CancellationToken cancellationToken);
}