namespace VolgaAsk.Application.Contracts.Knowledge;

public sealed record KnowledgeDocumentUpload(Stream Content, string Filename, string Title, DateOnly Date, DateOnly? EffectiveDate, Guid[]? TargetIds);