namespace VolgaAsk;

public record IntentDecision(
    IntentAction Action,
    string Topic,
    QuestionKind Kind = QuestionKind.NewQuestion,
    string SearchQuery = "",
    string Reply = "");