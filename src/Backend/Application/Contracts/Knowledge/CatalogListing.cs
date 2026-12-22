using VolgaAsk.Domain.ValueObjects.Knowledge;

namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed record CatalogListing(List<PortalDocument> Documents, PortalSync? Sync);