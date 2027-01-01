using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record ChatHistoryPage(ChatDraft? Draft, Guid? ActiveFileId, List<ChatHistoryEntry> Turns);