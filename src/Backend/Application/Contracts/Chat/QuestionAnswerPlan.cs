using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Chat;

public record QuestionAnswerPlan(string Text, QuestionKind Kind, string SearchQuery);