namespace VolgaAsk.Application.Contracts.Templates;

public sealed record TemplateUpload(string Filename, string Title, long Length, Stream Content);