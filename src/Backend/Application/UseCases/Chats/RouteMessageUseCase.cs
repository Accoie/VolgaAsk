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
    StartDocumentUseCase startDocument,
    ContinueDocumentUseCase continueDocument,
    ReviseDocumentUseCase reviseDocument)
{
    public async Task<ChatRoute> ExecuteAsync(MessageRoutingContext context, CancellationToken cancellationToken)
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
        switch (decision.Action)
        {
            case IntentAction.Question when decision.Kind is QuestionKind.SmallTalk or QuestionKind.OutOfScope:
                return new ChatRoute(SetAside(context.Draft), decision.Reply, DirectReplyKind: decision.Kind);
            case IntentAction.Question:
                return PlanQuestion(context, decision);
            case IntentAction.Document:
                string question = context.BuildQuestionWithTopic(decision.Topic);
                return await startDocument.ExecuteAsync(context, question, cancellationToken);
            case IntentAction.ContinueDocument when context.Draft.Document != null:
                if (!decision.HasFormInput)
                {
                    return DocumentRouteFactory.ResumeDocument(context.Draft, "");
                }

                return await continueDocument.ExecuteAsync(context, cancellationToken);
            default:
                return ApplyDecision(context, decision);
        }
    }

    private Task<IntentDecision> ClassifyAsync(MessageRoutingContext context, CancellationToken cancellationToken)
    {
        SendMessageCommand command = context.Command;
        if (command.Mode is ChatMode.Select or ChatMode.Confirm)
        {
            return Task.FromResult(new IntentDecision(IntentAction.ContinueDocument, "", HasFormInput: true));
        }

        ChatDraft draft = context.Draft;

        // Сводка содержит персональные данные и не нужна классификатору.
        string prompt = draft.State == DialogState.AwaitingGenerationConfirmation ? "" : draft.Message;
        IntentRequest request = new(
            command.Question,
            command.Mode,
            context.History,
            command.Choice,
            draft.State,
            prompt,
            draft.Paused,
            draft.RoutingQuestion,
            command.Role);
        return intentClassifier.ClassifyAsync(request, cancellationToken);
    }

    private static ChatRoute PlanQuestion(MessageRoutingContext context, IntentDecision decision)
    {
        ChatDraft draft = context.Draft;
        string question = draft.RoutingQuestion.Length > 0 ? decision.SearchQuery : context.Command.Question;
        QuestionAnswerPlan plan = new(question, decision.Kind, decision.SearchQuery);
        return new ChatRoute(SetAside(draft), Question: plan);
    }

    private static ChatDraft SetAside(ChatDraft draft)
    {
        return draft with { RoutingQuestion = "", Paused = draft.Document != null };
    }

    private static ChatRoute ApplyDecision(MessageRoutingContext context, IntentDecision decision)
    {
        if (string.IsNullOrWhiteSpace(decision.Reply))
        {
            throw new InvalidDataException("Модель не вернула реплику для выбранного действия.");
        }

        ChatDraft draft = context.Draft;
        switch (decision.Action)
        {
            case IntentAction.ListTemplates:
                return new ChatRoute(SetAside(draft), decision.Reply, DirectReplyKind: QuestionKind.TemplateCatalog);
            case IntentAction.Capabilities:
                return new ChatRoute(SetAside(draft), decision.Reply);
            case IntentAction.Cancel:
                return new ChatRoute(new ChatDraft(), decision.Reply);
            case IntentAction.Clarify:
                string topic = draft.RoutingQuestion.Length > 0 ? draft.RoutingQuestion : context.Command.Question;
                ChatDraft pending = draft with { RoutingQuestion = topic };
                return new ChatRoute(pending, decision.Reply);
            default:
                throw new InvalidDataException("Действие недоступно для текущего состояния диалога.");
        }
    }
}