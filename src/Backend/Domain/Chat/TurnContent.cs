namespace VolgaAsk;

public sealed record TurnContent(string Question, string Answer, AnswerSource[]? Sources, QuestionKind? Kind, long? ParentId);