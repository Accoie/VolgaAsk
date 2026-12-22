using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Application.Ports.Templates;

namespace VolgaAsk.Application.UseCases.Chats;

public sealed class GetChatSuggestionsUseCase(IPublishedTemplateReader templates, IKnowledgeDocumentTitleRepository documentTitleRepository)
{
    private const int TopicLimit = 3;

    public async Task<SuggestionTopics> ExecuteAsync(CancellationToken cancellationToken)
    {
        Task<List<string>> templateTitlesTask = templates.GetTemplateTitlesAsync(TopicLimit, cancellationToken);
        Task<List<string>> documentTitlesTask = documentTitleRepository.GetDocumentTitlesAsync(TopicLimit, cancellationToken);
        await Task.WhenAll(templateTitlesTask, documentTitlesTask);
        return new SuggestionTopics(await templateTitlesTask, await documentTitlesTask);
    }
}