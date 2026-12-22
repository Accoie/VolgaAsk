using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Services.Documents;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class ContinueDocumentUseCase(DocumentFormFiller formFiller)
{
    public async Task<ChatRoute> ExecuteAsync(MessageRoutingContext context, CancellationToken cancellationToken)
    {
        SendMessageCommand command = context.Command;
        bool hasExplicitSelection = command.Choice.HasValue || command.Mode == ChatMode.Document;
        string answer = hasExplicitSelection ? context.BuildQuestionWithTopic("") : command.Question;
        DocumentMode mode = ResolveFormMode(command.Mode);
        DocumentGenerationRequest request = new(answer, context.Draft.Document, mode, SelectedTemplateId: command.SelectedTemplateId);
        DocumentGenerationStep step = await formFiller.SubmitFormStepAsync(context.Chat.OwnerId, request, cancellationToken);
        return DocumentRouteFactory.CreateDocumentRoute(step);
    }

    private static DocumentMode ResolveFormMode(ChatMode mode)
    {
        return mode switch
        {
            ChatMode.Select => DocumentMode.Select,
            ChatMode.Confirm => DocumentMode.Confirm,
            _ => DocumentMode.Continue,
        };
    }
}