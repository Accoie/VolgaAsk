using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record AnswerGenerationContext(ChatKey Chat, ChatRoute Route, long? ParentTurnId, ConversationTurn[] History);