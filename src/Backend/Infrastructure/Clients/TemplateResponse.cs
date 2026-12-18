namespace VolgaAsk.Infrastructure.Clients;

public sealed record TemplateResponse(int Status, string MediaType, byte[] Body, string? Error = null);