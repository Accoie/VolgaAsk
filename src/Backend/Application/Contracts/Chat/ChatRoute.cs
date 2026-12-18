namespace VolgaAsk;

public record ChatRoute(ChatDraft Draft, string? Answer = null, QuestionPlan? Question = null, DocumentStep? Document = null);