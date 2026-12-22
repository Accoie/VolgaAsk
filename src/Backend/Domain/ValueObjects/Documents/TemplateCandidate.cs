namespace VolgaAsk.Domain.ValueObjects.Documents;

public sealed record TemplateCandidate(string Id, string Title, string Description, string[] Aliases);