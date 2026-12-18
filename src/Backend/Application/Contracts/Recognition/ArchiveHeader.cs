namespace VolgaAsk;

public sealed record ArchiveHeader(Guid Id, TemplateVersion Template, DateTimeOffset CreatedAt);