using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognizedField(string Key, string Caption, FieldValue Value);