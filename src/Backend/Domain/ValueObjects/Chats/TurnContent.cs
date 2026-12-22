using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Domain.ValueObjects.Chats;

public sealed record TurnContent(string Question, string Answer, AnswerSource[]? Sources, QuestionKind? Kind, long? ParentTurnId);