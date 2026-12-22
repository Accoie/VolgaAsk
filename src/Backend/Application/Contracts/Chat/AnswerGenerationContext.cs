using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record AnswerGenerationContext(ChatKey Chat, long? ParentTurnId, ConversationTurn[] History);