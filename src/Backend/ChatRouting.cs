using System.Text.Json;
using System.Text.Json.Serialization;

namespace VolgaAsk;

internal record ChatDraft(
    JsonElement? Document = null,
    [property: JsonPropertyName("routing_question")] string RoutingQuestion = "",
    bool Paused = false)
{
    internal static ChatDraft Load(string? saved)
    {
        if (saved is null)
            return new();

        var stored = JsonSerializer.Deserialize<JsonElement>(saved);
        var draft = stored.TryGetProperty("document", out _)
            ? stored.Deserialize<ChatDraft>(Documents.JsonOptions)!
            : new ChatDraft(stored, ReadText(stored, "routing_question"), ReadPaused(stored));
        if (!stored.TryGetProperty("document", out _) && draft.RoutingQuestion.Length > 0 &&
            draft.State == DialogState.AwaitingDocument && draft.TemplateId is null)
            return draft with { Document = null };

        return draft;
    }

    internal string? Save() => Document is null && RoutingQuestion.Length == 0
        ? null : JsonSerializer.Serialize(this, Documents.JsonOptions);

    internal DialogState? State => Document is { } document ? ReadText(document, "state") switch
    {
        "" => DialogState.AwaitingDocument,
        "REVIEW" => DialogState.AwaitingGenerationConfirmation,
        _ => document.GetProperty("state").Deserialize<DialogState>(Documents.JsonOptions)
    } : null;

    internal string[] Options => !Paused && RoutingQuestion.Length == 0 && State is (DialogState.CollectingData or DialogState.AwaitingDocument)
        && Document is { } document && document.TryGetProperty("options", out var options)
        ? options.Deserialize<string[]>() ?? [] : [];

    internal string? TemplateId => Document is { } document && document.TryGetProperty("template_id", out var id)
        ? id.GetString() : null;

    internal string Message => Document is { } document ? ReadText(document, "message") : "";

    private static string ReadText(JsonElement document, string property) =>
        document.TryGetProperty(property, out var value) && value.ValueKind == JsonValueKind.String
            ? value.GetString()! : "";

    private static bool ReadPaused(JsonElement document) =>
        document.TryGetProperty("paused", out var paused) && paused.ValueKind == JsonValueKind.True;
}

internal enum IntentAction { Question, Document, Clarify, Continue, Cancel, Pause, Resume, Revise }
public enum QuestionKind
{
    NewQuestion = 0, FollowUp = 1, SourceRequest = 2, Explanation = 3, Verification = 4, SmallTalk = 5, OutOfScope = 6
}
internal record IntentDecision(IntentAction Action, string Topic, QuestionKind Kind = QuestionKind.NewQuestion,
    [property: JsonPropertyName("search_query")] string SearchQuery = "");
internal record ChatRoute(ChatDraft Draft, string? Answer = null, QuestionPlan? Question = null, DocumentStep? Document = null);

public sealed class ChatRouting(IHttpClientFactory clients, Documents documents)
{
    private const int MaxQuestionLength = 4000;
    private const string ResumeMessage = "Продолжаем оформление.";
    private const string CancelMessage = "Создание документа отменено. Вы можете задать другой вопрос.";
    private const string PauseMessage = "Что вы хотите узнать?";
    private const string ResumeHint = " Чтобы вернуться к документу, напишите «продолжим оформление».";
    private const string AskForIntent = "Вы хотите оформить документ или получить справочный ответ?";
    private const string RepeatIntentChoice = "Выберите «Оформить документ» или «Получить справочный ответ». Можно ответить текстом.";

    internal async Task<ChatRoute> Route(string question, ChatDraft draft, ChatMode mode, string? previous,
        HistoryEntry[] history, ChatChoice? choice, CancellationToken ct)
    {
        var decision = await Classify(question, draft, mode, previous is not null, history, choice, ct);
        var pendingTopic = draft.RoutingQuestion;
        var query = choice.HasValue ? pendingTopic : AddTopic(pendingTopic.Length > 0 ? pendingTopic : decision.Topic, question);
        var hadClarification = pendingTopic.Length > 0;
        var updatedDraft = draft with { RoutingQuestion = "" };

        switch (decision.Action)
        {
            case IntentAction.Question:
                var plan = new QuestionPlan(hadClarification ? query : question, decision.Kind,
                    decision.SearchQuery.Length > 0 ? decision.SearchQuery : query);
                return new(updatedDraft with { Paused = draft.Document is not null }, Question: plan);
            case IntentAction.Document:
                return await StartDocument(query, updatedDraft, ct);
            case IntentAction.Continue when draft.Document is not null:
                var explicitSelection = choice.HasValue || mode == ChatMode.Document;
                var formMessage = explicitSelection && hadClarification ? query : question;
                return FromDocumentStep(await documents.ProcessMessage(formMessage, draft.Document, FormMode(mode), ct));
            case IntentAction.Cancel:
                return new(new ChatDraft(), CancelMessage);
            case IntentAction.Pause:
                return new(updatedDraft with { Paused = draft.Document is not null },
                    draft.Document is null ? PauseMessage : PauseMessage + ResumeHint);
            case IntentAction.Resume when draft.Document is not null:
                return ResumeDocument(updatedDraft);
            case IntentAction.Revise when mode == ChatMode.Revise || previous is not null:
                var revision = mode == ChatMode.Revise ? draft : ChatDraft.Load(previous);
                return FromDocumentStep(await documents.ProcessMessage(question, revision.Document, DocumentMode.Revise, ct));
            default:
                return hadClarification
                    ? new(draft, RepeatIntentChoice)
                    : new(draft with { RoutingQuestion = question }, AskForIntent);
        }
    }

    private static DocumentMode FormMode(ChatMode mode) => mode switch
    {
        ChatMode.Select => DocumentMode.Select,
        ChatMode.Confirm => DocumentMode.Confirm,
        _ => DocumentMode.Continue
    };

    private async Task<IntentDecision> Classify(string question, ChatDraft draft, ChatMode mode, bool hasPreviousDocument,
        HistoryEntry[] history, ChatChoice? choice, CancellationToken ct)
    {
        if (mode is ChatMode.Select or ChatMode.Confirm)
            return new(IntentAction.Continue, "");

        using var client = clients.CreateClient("intent-router");
        using var response = await client.PostAsJsonAsync("intent", new
        {
            question, mode, history, choice,
            document_state = draft.State,
            document_message = draft.State == DialogState.AwaitingGenerationConfirmation ? "" : draft.Message,
            paused = draft.Paused,
            routing_question = draft.RoutingQuestion,
            has_previous_document = hasPreviousDocument
        }, Documents.JsonOptions, ct);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<IntentDecision>(Documents.JsonOptions, ct)
            ?? throw new InvalidOperationException("Модуль классификации намерений не вернул результат.");
    }

    private async Task<ChatRoute> StartDocument(string question, ChatDraft draft, CancellationToken ct)
    {
        var step = await documents.ProcessMessage(question, null, DocumentMode.Start, ct);
        if (draft.TemplateId is not { } currentTemplateId)
            return FromDocumentStep(step);
        if (step.State == DialogState.AwaitingDocument && new ChatDraft(step.Session).Options.Length == 0)
            return new(draft, step.Answer);

        var selectedDraft = new ChatDraft(step.Session);
        return selectedDraft.TemplateId == currentTemplateId
            ? ResumeDocument(draft)
            : FromDocumentStep(step);
    }

    private static ChatRoute FromDocumentStep(DocumentStep step)
    {
        var finished = step.State is DialogState.Generated or DialogState.Cancelled;
        return new(new ChatDraft(finished ? null : step.Session), step.Answer, Document: step);
    }

    private static ChatRoute ResumeDocument(ChatDraft draft)
    {
        var resumed = draft with { Paused = false };
        var answer = ResumeMessage + "\n" + draft.Message;
        if (draft.State == DialogState.AwaitingGenerationConfirmation)
            return FromDocumentStep(new DocumentStep(answer, draft.Document!.Value, draft.State.Value, null));
        return new(resumed, answer);
    }

    private static string AddTopic(string topic, string question)
    {
        var available = MaxQuestionLength - question.Length - 1;
        if (topic.Length == 0 || available <= 0 || question.Contains(topic, StringComparison.OrdinalIgnoreCase))
            return question;

        return topic[..Math.Min(topic.Length, available)] + "\n" + question;
    }
}
