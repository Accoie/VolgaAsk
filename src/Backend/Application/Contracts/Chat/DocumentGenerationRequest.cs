using VolgaAsk.Domain.ValueObjects;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record DocumentGenerationRequest(
    string Question,
    DocumentSession? Session,
    DocumentMode Mode,
    Dictionary<string, FieldValue>? Profile = null,
    string? SelectedTemplateId = null,
    bool PrepareOnly = false);