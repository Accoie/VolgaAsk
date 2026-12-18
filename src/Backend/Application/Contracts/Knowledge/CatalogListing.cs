namespace VolgaAsk;

public sealed record CatalogListing(List<PortalDocument> Documents, PortalSync? Sync);