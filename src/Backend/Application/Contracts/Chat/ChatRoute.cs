using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public record ChatRoute(ChatDraft Draft, string? Answer = null, QuestionAnswerPlan? Question = null, DocumentGenerationStep? Document = null, QuestionKind? DirectReplyKind = null);