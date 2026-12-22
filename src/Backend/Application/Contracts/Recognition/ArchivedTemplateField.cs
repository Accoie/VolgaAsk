namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record ArchivedTemplateField(string TemplateId, int Revision, string Title, string Key, string Caption, bool IsApplicantName);