using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record KnowledgeAnswerContext(ChatKey Chat, QuestionAnswerPlan Plan, long? ParentTurnId, ConversationTurn[] History);