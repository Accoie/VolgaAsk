using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Application.Services.Documents;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class StartDocumentUseCase(
    IDocumentGenerator documentGenerator,
    DocumentFormFiller formFiller,
    IPublishedTemplateReader templates)
{
    public async Task<ChatRoute> ExecuteAsync(MessageRoutingContext context, string question, CancellationToken cancellationToken)
    {
        ChatDraft draft = context.Draft with { RoutingQuestion = "" };
        DocumentGenerationRequest request = await PrepareRequestAsync(context, question, cancellationToken);
        DocumentGenerationStep step = await documentGenerator.GenerateStepAsync(request, cancellationToken);
        if (RequestsCurrentTemplateFields(draft, step))
        {
            return DocumentRouteFactory.ResumeDocument(draft);
        }

        if (HasNoTemplateCandidates(step))
        {
            return new DirectReplyRoute(draft, step.Answer);
        }

        DocumentGenerationStep result = await formFiller.FillRequestedFieldsAsync(context.Chat.OwnerId, request, step, cancellationToken);
        return DocumentRouteFactory.CreateDocumentRoute(result);
    }

    private async Task<DocumentGenerationRequest> PrepareRequestAsync(
        MessageRoutingContext context, string question, CancellationToken cancellationToken)
    {
        bool prepareOnly = context.Draft.TemplateId != null;
        if (context.Command.SelectedTemplateId is not string id)
        {
            return new(question, null, DocumentMode.Start, PrepareOnly: prepareOnly);
        }

        TemplateCandidate[] published = await templates.ListPublishedAsync(cancellationToken);
        TemplateCandidate? selected = Array.Find(published, item => item.Id == id && item.Title == question);
        if (selected is null)
        {
            throw new ChatServiceException("Шаблон изменён или снят с публикации. Откройте каталог заново.");
        }

        DocumentSession selection = new() { State = DialogState.AwaitingDocument, Candidates = [selected] };
        return new(question, selection, DocumentMode.Select, SelectedTemplateId: id, PrepareOnly: prepareOnly);
    }

    private static bool RequestsCurrentTemplateFields(ChatDraft draft, DocumentGenerationStep step)
    {
        if (draft.TemplateId is null || step.RequestedKeys is null)
        {
            return false;
        }

        return step.Session.TemplateId == draft.TemplateId;
    }

    private static bool HasNoTemplateCandidates(DocumentGenerationStep step)
    {
        if (step.State != DialogState.AwaitingDocument)
        {
            return false;
        }

        ChatDraft selection = new(step.Session);
        return selection.TemplateId is null && selection.Options.Length == 0;
    }
}