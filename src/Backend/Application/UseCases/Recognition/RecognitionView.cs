namespace VolgaAsk;

internal static class RecognitionView
{
    internal static RecognitionDetails BuildDetails(ArchiveEntry document, List<ArchivedField> fields)
    {
        Dictionary<string, FieldValue> remaining = new(document.Values);
        List<RecognizedField> entries = [];
        foreach (ArchivedField field in fields)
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