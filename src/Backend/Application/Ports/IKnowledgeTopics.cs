namespace VolgaAsk;

public interface IKnowledgeTopics
{
    Task<List<string>> GetTitlesAsync(int limit, CancellationToken cancellationToken);
}