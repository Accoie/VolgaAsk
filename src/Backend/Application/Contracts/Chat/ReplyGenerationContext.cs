using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record ReplyGenerationContext(ChatSnapshot Snapshot, SendMessageCommand Command, ChatDraft Draft);