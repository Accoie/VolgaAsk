namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognitionArchiveHeader(Guid Id, TemplateVersion Template, DateTimeOffset CreatedAt);