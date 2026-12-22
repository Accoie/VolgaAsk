using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public record ChatReply(string Text, AnswerSource[]? Sources = null);