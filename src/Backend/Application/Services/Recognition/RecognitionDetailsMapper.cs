using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Application.Services.Recognition;

internal static class RecognitionDetailsMapper
{
    internal static RecognitionDetails MapRecognitionDetails(RecognitionArchiveEntry document, List<ArchivedTemplateField> fields)
    {
        Dictionary<string, FieldValue> remaining = new(document.Values);
        List<RecognizedField> entries = [];
        foreach (ArchivedTemplateField field in fields)
        {
            if (remaining.Remove(field.Key, out FieldValue value))
            {
                entries.Add(new RecognizedField(field.Key, field.Caption, value));
            }
        }

        foreach ((string key, FieldValue value) in remaining)
        {
            entries.Add(new RecognizedField(key, key, value));
        }

        string title = fields.FirstOrDefault()?.Title ?? document.Template.TemplateId;
        return new RecognitionDetails(document.Id, title, document.CreatedAt, entries, document.Source);
    }
}