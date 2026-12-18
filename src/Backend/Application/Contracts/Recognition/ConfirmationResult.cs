namespace VolgaAsk;

public sealed record ConfirmationResult(bool Saved, Dictionary<string, string>? Errors = null);