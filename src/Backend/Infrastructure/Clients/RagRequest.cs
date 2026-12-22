using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Infrastructure.Clients;

internal sealed record RagRequest(
    string Question,
    ConversationTurn[] History,
    [property: System.Text.Json.Serialization.JsonPropertyName("search_query")] string SearchQuery,
    QuestionKind Kind,
    ChatSource[] Sources);