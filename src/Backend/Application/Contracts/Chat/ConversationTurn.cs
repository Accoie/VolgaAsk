using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Chat;

public record ConversationTurn(long Id, string Question, string Answer, QuestionKind? Kind, long? ParentTurnId);