namespace VolgaAsk;

public record ChatDraft(
    DocumentSession? Document = null,
    string RoutingQuestion = "",
    bool Paused = false)
{
    public bool CanAnswerForm => Document != null && !Paused && RoutingQuestion.Length == 0;

    public DialogState? State => Document?.State;

    public string? TemplateId => Document?.TemplateId;

    public string Message => Document?.Message ?? "";

    public string[] Options
    {
        get
        {
            bool awaitingChoice = State is DialogState.CollectingData or DialogState.AwaitingDocument;
            if (!CanAnswerForm || !awaitingChoice)
            {
                return [];
            }

            return Document?.Options ?? [];
        }
    }

    public bool IsEmpty => Document is null && RoutingQuestion.Length == 0;
}