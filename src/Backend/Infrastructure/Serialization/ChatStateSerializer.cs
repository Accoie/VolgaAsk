using System.Text.Json;
using System.Text.Json.Serialization;

using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Infrastructure.Serialization;

/// <summary>Поддерживает обёртку чата и отдельные сессии из ревизий готовых файлов.</summary>
internal static class ChatStateSerializer
{
    internal static ChatDraft DeserializeDraft(string saved)
    {
        using JsonDocument json = JsonDocument.Parse(saved);
        JsonElement root = json.RootElement;
        Snapshot snapshot = root.Deserialize<Snapshot>(CoreServiceJson.Options) ?? throw new JsonException();
        if (root.TryGetProperty("document", out _))
        {
            return new(snapshot.Document, snapshot.RoutingQuestion, snapshot.Paused, snapshot.AwaitingCancellation);
        }

        DocumentSession? session = root.Deserialize<DocumentSession>(CoreServiceJson.Options);
        bool isClarificationOnly = snapshot.RoutingQuestion.Length > 0 &&
            session is { State: DialogState.AwaitingDocument, TemplateId: null };
        return new(isClarificationOnly ? null : session, snapshot.RoutingQuestion, snapshot.Paused, snapshot.AwaitingCancellation);
    }

    internal static string SerializeDraft(ChatDraft draft)
    {
        return JsonSerializer.Serialize(new Snapshot(draft.Document, draft.RoutingQuestion, draft.Paused, draft.AwaitingCancellation), CoreServiceJson.Options);
    }

    internal static DocumentSession DeserializeRevision(string saved)
    {
        using JsonDocument json = JsonDocument.Parse(saved);
        if (!json.RootElement.TryGetProperty("document", out _))
        {
            return json.RootElement.Deserialize<DocumentSession>(CoreServiceJson.Options) ?? throw new JsonException();
        }

        Revision revision = json.RootElement.Deserialize<Revision>(CoreServiceJson.Options) ?? throw new JsonException();
        return revision.Document with { AllowExternalReview = revision.AllowExternalReview };
    }

    internal static string SerializeRevision(DocumentSession session)
    {
        return JsonSerializer.Serialize(new Revision(session, session.AllowExternalReview), CoreServiceJson.Options);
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
        bool Paused = false,
        bool AwaitingCancellation = false);
}