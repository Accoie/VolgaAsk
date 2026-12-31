using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Application.UseCases.Chats;

public sealed class ListChatTemplatesUseCase(IPublishedTemplateReader templates)
{
    public async Task<List<ChatOption>> ExecuteAsync(CancellationToken cancellationToken)
    {
        TemplateCandidate[] published = await templates.ListPublishedAsync(cancellationToken);
        return published.Select(ChatDraft.ToTemplateOption).ToList();
    }
}