namespace VolgaAsk;

public sealed record PdfUpload(Stream Content, string Filename, string Title, DateOnly Date, DateOnly? EffectiveDate, Guid[]? TargetIds);