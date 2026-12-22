namespace VolgaAsk.Application.Contracts.Chat;

public sealed record ChatSnapshot(Domain.Entities.Chat Chat, List<ConversationTurn> RecentTurns, long? LastTurnId);