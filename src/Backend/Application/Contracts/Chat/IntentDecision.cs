using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Chat;

public record IntentDecision(
    IntentAction Action,
    string Topic = "",
    QuestionKind QuestionKind = QuestionKind.NewQuestion,
    string SearchQuery = "",
    bool HasFormInput = false);