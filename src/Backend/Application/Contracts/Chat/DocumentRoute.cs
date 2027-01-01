using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record DocumentRoute(ChatDraft Draft, DocumentGenerationStep Step)
    : ChatRoute(Draft, null);