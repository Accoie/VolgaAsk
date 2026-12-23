namespace VolgaAsk.Application.Contracts.Chat;

public sealed record AnswerRequest(QuestionAnswerPlan Plan, ConversationTurn[] History, ChatSource[] Sources);