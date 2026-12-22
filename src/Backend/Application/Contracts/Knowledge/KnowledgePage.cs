namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed record KnowledgePage(List<KnowledgeItem> Items, int LibraryCount, int PortalCount, PortalSync? Sync, bool HasPending);