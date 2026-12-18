namespace VolgaAsk;

public sealed record RecognitionFields(string TemplateId, int Revision, Dictionary<string, FieldValue> Values);