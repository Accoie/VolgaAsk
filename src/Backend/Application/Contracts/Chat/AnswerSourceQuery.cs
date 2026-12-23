using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record AnswerSourceQuery(ChatKey Chat, long TurnId, Guid DocumentId);