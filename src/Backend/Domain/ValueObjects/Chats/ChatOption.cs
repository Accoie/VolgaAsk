namespace VolgaAsk.Domain.ValueObjects.Chats;

public sealed record ChatOption(string Label, string? TemplateId = null, string? Description = null);