namespace VolgaAsk;

public sealed record DocumentRequest(
    string Question,
    DocumentSession? Session,
    DocumentMode Mode,
    Dictionary<string, FieldValue>? Profile = null,
    string? SelectedTemplateId = null,
    bool PrepareOnly = false);