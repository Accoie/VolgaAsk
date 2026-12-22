namespace VolgaAsk;

public sealed record KnowledgePage(List<KnowledgeItem> Items, int LibraryCount, int PortalCount, PortalSync? Sync, bool HasPending);