namespace VolgaAsk;

public interface IPublishedTemplates
{
    Task<List<string>> GetTitlesAsync(int limit, CancellationToken cancellationToken);
}