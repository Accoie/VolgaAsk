using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Services.Documents;
using VolgaAsk.Application.UseCases.Documents;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Chats;

/// <summary>Выбирает сценарий диалога, сохраняя черновик при переключении на справочный вопрос.</summary>
public sealed class RouteMessageUseCase(
    IChatIntentClassifier intentClassifier,
    AssistantMessageOptions messages,
    RequestDocumentCancellationUseCase requestCancellation,
    StartDocumentUseCase startDocument,
    ContinueDocumentUseCase continueDocument,
    ReviseDocumentUseCase reviseDocument)
{
    public async Task<ChatRoute> ExecuteAsync(MessageRoutingContext context, CancellationToken cancellationToken)
    {
        if (context.Command.Mode == ChatMode.ConfirmCancellation)
        {
            return new DirectReplyRoute(new ChatDraft(), messages.Cancellation);
        }

        ChatDraft draft = context.Draft with { AwaitingCancellation = false };
        if (context.Command.Mode == ChatMode.KeepDraft)
        {
            return DocumentRouteFactory.ResumeDocument(draft);
        }

        ChatRoute route = await RouteInputAsync(context with { Draft = draft }, cancellationToken);
        if (route is DocumentRoute { Step.State: DialogState.Cancelled } && draft.Document != null)
        {
            return await requestCancellation.ExecuteAsync(draft, cancellationToken);
        }

        return route;
    }

    private async Task<ChatRoute> RouteInputAsync(MessageRoutingContext context, CancellationToken cancellationToken)
    {
        if (context.Command.ReviseFile is Guid fileId)
        {
            return await reviseDocument.ExecuteAsync(context, fileId, cancellationToken);
        }

        if (context.Command is { Mode: ChatMode.Document, SelectedTemplateId: not null })
        {
            return await startDocument.ExecuteAsync(context, context.Command.Question, cancellationToken);
        }

        IntentDecision decision = await ClassifyAsync(context, cancellationToken);
        ChatDraft draft = context.Draft;
        switch (decision.Action)
        {
            case IntentAction.Chat:
                return new ConversationRoute(PauseDraftForReply(draft), decision.QuestionKind);
            case IntentAction.KnowledgeQuestion:
                return CreateKnowledgeQuestionRoute(context, decision);
            case IntentAction.ListTemplates:
                return new DirectReplyRoute(PauseDraftForReply(draft), messages.TemplateSelection, QuestionKind.TemplateCatalog);
            case IntentAction.Cancel:
                return await requestCancellation.ExecuteAsync(draft, cancellationToken);
            case IntentAction.Clarify:
                return CreateClarificationRoute(context);
            case IntentAction.Document:
                string question = context.BuildQuestionWithTopic(decision.Topic);
                return await startDocument.ExecuteAsync(context, question, cancellationToken);
            case IntentAction.ContinueDocument when draft.Document != null:
                if (!decision.HasFormInput)
                {
                    return DocumentRouteFactory.ResumeDocument(draft);
                }

                return await continueDocument.ExecuteAsync(context, cancellationToken);
            default:
                throw new InvalidDataException("Действие недоступно для текущего состояния диалога.");
        }
    }

    private Task<IntentDecision> ClassifyAsync(MessageRoutingContext context, CancellationToken cancellationToken)
    {
        SendMessageCommand command = context.Command;
        if (command.Mode is ChatMode.Select or ChatMode.Confirm)
        {
            return Task.FromResult(new IntentDecision(IntentAction.ContinueDocument, HasFormInput: true));
        }

        ChatDraft draft = context.Draft;

        // Сводка содержит персональные данные и не нужна классификатору.
        string draftMessage = draft.State == DialogState.AwaitingGenerationConfirmation ? "" : draft.Message;
        IntentRequest request = new(
            command.Question,
            command.Mode,
            context.History,
            command.Choice,
            draft.State,
            draftMessage,
            draft.Paused,
            draft.RoutingQuestion);
        return intentClassifier.ClassifyAsync(request, cancellationToken);
    }

    private static KnowledgeQuestionRoute CreateKnowledgeQuestionRoute(MessageRoutingContext context, IntentDecision decision)
    {
        string question = context.Draft.RoutingQuestion.Length > 0 ? decision.SearchQuery : context.Command.Question;
        QuestionAnswerPlan plan = new(question, decision.QuestionKind, decision.SearchQuery);
        return new KnowledgeQuestionRoute(PauseDraftForReply(context.Draft), plan);
    }

    private static ChatDraft PauseDraftForReply(ChatDraft draft)
    {
        return draft with { RoutingQuestion = "", Paused = draft.Document != null };
    }

    private DirectReplyRoute CreateClarificationRoute(MessageRoutingContext context)
    {
        ChatDraft draft = context.Draft;
        string topic = draft.RoutingQuestion.Length > 0 ? draft.RoutingQuestion : context.Command.Question;
        return new DirectReplyRoute(draft with { RoutingQuestion = topic }, messages.Clarification);
    }
}