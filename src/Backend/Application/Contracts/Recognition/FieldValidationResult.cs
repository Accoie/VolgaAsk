using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record FieldValidationResult(Dictionary<string, FieldValue> Values, Dictionary<string, string> Errors);