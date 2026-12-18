namespace VolgaAsk;

public sealed record MessageContext(ChatSnapshot Snapshot, Ask Input, ChatDraft Draft);