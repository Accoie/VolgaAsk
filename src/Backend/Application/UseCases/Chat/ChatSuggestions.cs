namespace VolgaAsk;

public sealed class ChatSuggestions(IPublishedTemplates templates, IKnowledgeTopics knowledge)
{
    private const int TopicLimit = 3;

    public async Task<SuggestionTopics> GetTopicsAsync(CancellationToken cancellationToken)
    {
        Task<List<string>> titles = templates.GetTitlesAsync(TopicLimit, cancellationToken);
        Task<List<string>> documents = knowledge.GetTitlesAsync(TopicLimit, cancellationToken);
        await Task.WhenAll(titles, documents);
        return new SuggestionTopics(await titles, await documents);
    }
}