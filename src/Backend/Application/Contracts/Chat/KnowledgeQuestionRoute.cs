using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record KnowledgeQuestionRoute(ChatDraft Draft, QuestionAnswerPlan Plan)
    : ChatRoute(Draft, Plan.Kind);