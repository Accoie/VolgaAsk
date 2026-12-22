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
        if (draft.TemplateId != null && step.Session.TemplateId == draft.TemplateId && step.RequestedKeys != null)
        {
            return DocumentRouteFactory.ResumeDocument(draft, "");
        }

        ChatDraft selectedDraft = new ChatDraft(step.Session);
        bool hasNoCandidates = step.State == DialogState.AwaitingDocument &&
            selectedDraft.TemplateId == null && selectedDraft.Options.Length == 0;
        if (hasNoCandidates)
        {
            return new ChatRoute(draft, step.Answer);
        }

        DocumentGenerationStep result = await formFiller.FillRequestedFieldsAsync(context.Chat.OwnerId, request, step, cancellationToken);
        return DocumentRouteFactory.CreateDocumentRoute(result);
    }
}