namespace VolgaAsk;

public sealed class ChatSuggestions(IPublishedTemplates templates, IKnowledgeQueries knowledge)
{
    private const int TopicLimit = 3;

    public async Task<SuggestionTopics> GetTopicsAsync(CancellationToken cancellationToken)
    {
        ListWindow window = new() { Limit = TopicLimit };
        List<AmendmentTarget> documents = await knowledge.GetTargetsAsync(window, cancellationToken);
        List<string> titles = await GetTemplateTitlesAsync(cancellationToken);
        return new SuggestionTopics(titles, documents.Select(document => document.Title).ToList());
    }

    private async Task<List<string>> GetTemplateTitlesAsync(CancellationToken cancellationToken)
    {
        try
        {
            return await templates.GetTitlesAsync(TopicLimit, cancellationToken);
        }
        catch (HttpRequestException)
        {
            return [];
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            return [];
        }
    }
}