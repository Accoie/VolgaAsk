using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Application.UseCases.Documents;

/// <summary>Сохраняет исходную форму до явного выбора пользователя.</summary>
public sealed class RequestDocumentCancellationUseCase(IPublishedTemplateReader templates, AssistantMessageOptions messages)
{
    public async Task<DirectReplyRoute> ExecuteAsync(ChatDraft draft, CancellationToken cancellationToken)
    {
        if (draft.Document is null)
        {
            return new DirectReplyRoute(new ChatDraft(), messages.Cancellation);
        }

        string? title = await FindTitleAsync(draft.Document, cancellationToken);
        string question = string.IsNullOrWhiteSpace(title)
            ? messages.CancellationPrompt
            : messages.NamedCancellationPrompt.Replace("{title}", title, StringComparison.Ordinal);

        ChatDraft pending = draft with { RoutingQuestion = "", AwaitingCancellation = true };
        return new DirectReplyRoute(pending, question);
    }

    private async Task<string?> FindTitleAsync(DocumentSession document, CancellationToken cancellationToken)
    {
        if (document.TemplateId is null)
        {
            return null;
        }

        string? title = document.Candidates.FirstOrDefault(candidate => candidate.Id == document.TemplateId)?.Title;
        if (title != null)
        {
            return title;
        }

        TemplateCandidate[] published = await templates.ListPublishedAsync(cancellationToken);
        return published.FirstOrDefault(candidate => candidate.Id == document.TemplateId)?.Title;
    }
}