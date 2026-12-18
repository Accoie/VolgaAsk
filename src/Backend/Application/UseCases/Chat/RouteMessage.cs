namespace VolgaAsk;

/// <summary>Выбирает сценарий диалога, сохраняя черновик при переключении на справочный вопрос.</summary>
public sealed class RouteMessage(IIntentClassifier classifier, FillDocument documents)
{
    public async Task<ChatRoute> RouteAsync(RoutingContext context, CancellationToken cancellationToken)
    {
        IntentDecision decision = await ClassifyAsync(context, cancellationToken);
        switch (decision.Action)
        {
            case IntentAction.Question:
                return PlanQuestion(context, decision);
            case IntentAction.Document:
                string question = context.BuildQuestionWithTopic(decision.Topic);
                return await documents.StartAsync(context, question, cancellationToken);
            case IntentAction.Continue when context.Draft.Document != null:
                return await documents.ContinueAsync(context, cancellationToken);
            case IntentAction.Revise when context.Input.Mode == ChatMode.Revise || context.PreviousFileId.HasValue:
                return await documents.ReviseAsync(context, cancellationToken);
            default:
                return ApplyDecision(context, decision);
        }
    }

    private Task<IntentDecision> ClassifyAsync(RoutingContext context, CancellationToken cancellationToken)
    {
        Ask input = context.Input;
        if (input.Mode is ChatMode.Select or ChatMode.Confirm)
        {
            return Task.FromResult(new IntentDecision(IntentAction.Continue, ""));
        }

        ChatDraft draft = context.Draft;

        // Сводка содержит персональные данные и не нужна классификатору.
        string prompt = draft.State == DialogState.AwaitingGenerationConfirmation ? "" : draft.Message;
        IntentRequest request = new(
            input.Question,
            input.Mode,
            context.History,
            input.Choice,
            draft.State,
            prompt,
            draft.Paused,
            draft.RoutingQuestion,
            context.PreviousFileId.HasValue);
        return classifier.ClassifyAsync(request, cancellationToken);
    }

    private static ChatRoute PlanQuestion(RoutingContext context, IntentDecision decision)
    {
        string query = context.BuildQuestionWithTopic(decision.Topic);
        ChatDraft draft = context.Draft;
        string question = draft.RoutingQuestion.Length > 0 ? query : context.Input.Question;
        string search = decision.SearchQuery.Length > 0 ? decision.SearchQuery : query;
        QuestionPlan plan = new(question, decision.Kind, search);
        ChatDraft next = draft with { RoutingQuestion = "", Paused = draft.Document != null };
        return new ChatRoute(next, Question: plan);
    }

    private static ChatRoute ApplyDecision(RoutingContext context, IntentDecision decision)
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
                return FillDocument.Resume(draft, decision.Reply);
            case IntentAction.Clarify:
                string topic = draft.RoutingQuestion.Length > 0 ? draft.RoutingQuestion : context.Input.Question;
                ChatDraft pending = draft with { RoutingQuestion = topic };
                return new ChatRoute(pending, decision.Reply);
            default:
                throw new InvalidDataException("Действие недоступно для текущего состояния диалога.");
        }
    }
}