namespace VolgaAsk;

public record ChatReply(string Text, AnswerSource[]? Sources = null);