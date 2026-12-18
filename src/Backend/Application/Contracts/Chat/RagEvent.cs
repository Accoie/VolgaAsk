namespace VolgaAsk;

public record RagEvent(StreamEventType Type, string Text = "", AnswerSource[]? Sources = null);