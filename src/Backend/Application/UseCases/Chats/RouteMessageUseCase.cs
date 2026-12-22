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
        IntentDecision decision = await ClassifyAsync(context, cancellationToken);
        switch (decision.Action)
        {
            case IntentAction.Question:
                return PlanQuestion(context, decision);
            case IntentAction.Document:
                string question = context.BuildQuestionWithTopic(decision.Topic);
                return await startDocument.ExecuteAsync(context, question, cancellationToken);
            case IntentAction.Continue when context.Draft.Document != null:
                return await continueDocument.ExecuteAsync(context, cancellationToken);
            case IntentAction.Revise when context.ActiveFileId.HasValue:
                return await reviseDocument.ExecuteAsync(context, cancellationToken);
            default:
                return ApplyDecision(context, decision);
        }
    }

    private Task<IntentDecision> ClassifyAsync(MessageRoutingContext context, CancellationToken cancellationToken)
    {
        SendMessageCommand command = context.Command;
        if (command.Mode is ChatMode.Select or ChatMode.Confirm)
        {
            return Task.FromResult(new IntentDecision(IntentAction.Continue, ""));
        }

        if (command.Mode == ChatMode.Revise)
        {
            return Task.FromResult(new IntentDecision(IntentAction.Revise, ""));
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
            context.ActiveFileId.HasValue);
        return intentClassifier.ClassifyAsync(request, cancellationToken);
    }

    private static ChatRoute PlanQuestion(MessageRoutingContext context, IntentDecision decision)
    {
        ChatDraft draft = context.Draft;
        string question = draft.RoutingQuestion.Length > 0 ? decision.SearchQuery : context.Command.Question;
        QuestionAnswerPlan plan = new(question, decision.Kind, decision.SearchQuery);
        ChatDraft next = draft with { RoutingQuestion = "", Paused = draft.Document != null };
        return new ChatRoute(next, Question: plan);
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
            case IntentAction.Cancel:
                return new ChatRoute(new ChatDraft(), decision.Reply);
            case IntentAction.Pause when draft.Document != null:
                ChatDraft paused = draft with { Paused = true, RoutingQuestion = "" };
                return new ChatRoute(paused, decision.Reply);
            case IntentAction.Resume when draft.Document != null:
                return DocumentRouteFactory.ResumeDocument(draft, decision.Reply);
            case IntentAction.Clarify:
                string topic = draft.RoutingQuestion.Length > 0 ? draft.RoutingQuestion : context.Command.Question;
                ChatDraft pending = draft with { RoutingQuestion = topic };
                return new ChatRoute(pending, decision.Reply);
            default:
                throw new InvalidDataException("Действие недоступно для текущего состояния диалога.");
        }
    }
}