namespace VolgaAsk;

public sealed record DocumentSession
{
    public bool AllowExternalReview { get; init; }

    public DialogState State { get; init; }

    public string? TemplateId { get; init; }

    public string Message { get; init; } = "";

    public string[] Options { get; init; } = [];

    // Значения формы, история правок и кандидаты принадлежат генератору.
    public string Form { get; init; } = "{}";
}