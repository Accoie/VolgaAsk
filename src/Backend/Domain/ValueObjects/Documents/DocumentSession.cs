using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Domain.ValueObjects.Documents;

public sealed record DocumentSession
{
    public bool AllowExternalReview { get; init; }

    public DialogState State { get; init; }

    public string? TemplateId { get; init; }

    public string Message { get; init; } = "";

    public string[] Options { get; init; } = [];

    public TemplateCandidate[] Candidates { get; init; } = [];

    // Значения формы и история правок принадлежат генератору.
    public string? Form { get; init; }
}