namespace VolgaAsk.Infrastructure.Clients;

internal sealed record RagRequest(
    string Question,
    HistoryEntry[] History,
    [property: System.Text.Json.Serialization.JsonPropertyName("search_query")] string SearchQuery,
    QuestionKind Kind,
    ChatSource[] Sources);