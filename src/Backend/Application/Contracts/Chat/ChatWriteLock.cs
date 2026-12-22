using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record ChatWriteLock(ChatKey Chat, Guid Token, DateTime ExpiresAt);