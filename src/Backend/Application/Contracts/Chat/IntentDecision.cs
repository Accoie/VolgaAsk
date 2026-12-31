using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Chat;

public record IntentDecision(
    IntentAction Action,
    string Topic,
    QuestionKind Kind = QuestionKind.NewQuestion,
    string SearchQuery = "",
    string Reply = "",
    bool HasFormInput = false);