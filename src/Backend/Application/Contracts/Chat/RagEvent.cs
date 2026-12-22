using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public record RagEvent(StreamEventType Type, string Text = "", AnswerSource[]? Sources = null);