namespace VolgaAsk;

public sealed record CheckedFields(Dictionary<string, FieldValue> Values, Dictionary<string, string> Errors);