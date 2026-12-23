using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Application.Services.Documents;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class StartDocumentUseCase(IDocumentGenerator documentGenerator, DocumentFormFiller formFiller)
{
    public async Task<ChatRoute> ExecuteAsync(MessageRoutingContext context, string question, CancellationToken cancellationToken)
    {
        ChatDraft draft = context.Draft with { RoutingQuestion = "" };
        DocumentGenerationRequest request = new(question, null, DocumentMode.Start, PrepareOnly: draft.TemplateId != null);
        DocumentGenerationStep step = await documentGenerator.GenerateStepAsync(request, cancellationToken);
        if (RequestsCurrentTemplateFields(draft, step))
        {
            return DocumentRouteFactory.ResumeDocument(draft, "");
        }

        if (HasNoTemplateCandidates(step))
        {
            return new ChatRoute(draft, step.Answer);
        }

        DocumentGenerationStep result = await formFiller.FillRequestedFieldsAsync(context.Chat.OwnerId, request, step, cancellationToken);
        return DocumentRouteFactory.CreateDocumentRoute(result);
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