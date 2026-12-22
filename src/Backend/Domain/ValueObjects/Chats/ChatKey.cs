namespace VolgaAsk.Domain.ValueObjects.Chats;

public sealed record ChatKey(Guid OwnerId, Guid ChatId);