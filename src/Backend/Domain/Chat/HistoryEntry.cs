namespace VolgaAsk;

public record HistoryEntry(long Id, string Question, string Answer, QuestionKind? Kind, long? ParentTurnId);