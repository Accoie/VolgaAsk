namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognitionConfirmationResult(bool Saved, Dictionary<string, string>? Errors = null);