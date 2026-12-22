namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognitionTemplateSummary(TemplateVersion Version, string Title, string? ApplicantKey);