using System.Text.Json;
using System.Text.Json.Serialization;

namespace VolgaAsk.Infrastructure.Serialization;

/// <summary>Поддерживает обёртку чата и отдельные сессии из ревизий готовых файлов.</summary>
internal static class ChatStateSerializer
{
    internal static ChatDraft DeserializeDraft(string saved)
    {
        using JsonDocument json = JsonDocument.Parse(saved);
        JsonElement root = json.RootElement;
        Snapshot snapshot = root.Deserialize<Snapshot>(ServiceJson.Options) ?? throw new JsonException();
        if (root.TryGetProperty("document", out _))
        {
            return new(snapshot.Document, snapshot.RoutingQuestion, snapshot.Paused);
        }

        DocumentSession? session = root.Deserialize<DocumentSession>(ServiceJson.Options);
        bool clarificationOnly = snapshot.RoutingQuestion.Length > 0 &&
            session is { State: DialogState.AwaitingDocument, TemplateId: null };
        return new(clarificationOnly ? null : session, snapshot.RoutingQuestion, snapshot.Paused);
    }

    internal static string SerializeDraft(ChatDraft draft)
    {
        return JsonSerializer.Serialize(new Snapshot(draft.Document, draft.RoutingQuestion, draft.Paused), ServiceJson.Options);
    }

    internal static DocumentSession DeserializeRevision(string saved)
    {
        using JsonDocument json = JsonDocument.Parse(saved);
        if (!json.RootElement.TryGetProperty("document", out _))
        {
            return json.RootElement.Deserialize<DocumentSession>(ServiceJson.Options) ?? throw new JsonException();
        }

        Revision revision = json.RootElement.Deserialize<Revision>(ServiceJson.Options) ?? throw new JsonException();
        return revision.Document with { AllowExternalReview = revision.AllowExternalReview };
    }

    internal static string SerializeRevision(DocumentSession session)
    {
        return JsonSerializer.Serialize(new Revision(session, session.AllowExternalReview), ServiceJson.Options);
    }

    internal static string SerializeSources(AnswerSource[] sources)
    {
        return JsonSerializer.Serialize(sources);
    }

    internal static AnswerSource[] DeserializeSources(string sources)
    {
        return JsonSerializer.Deserialize<AnswerSource[]>(sources) ?? [];
    }

    private sealed record Revision(DocumentSession Document, bool AllowExternalReview);

    private sealed record Snapshot(
        DocumentSession? Document,
        [property: JsonPropertyName("routing_question")] string RoutingQuestion = "",
        bool Paused = false);
}