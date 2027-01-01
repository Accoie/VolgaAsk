using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Domain.ValueObjects.Chats;

public record ChatDraft(
    DocumentSession? Document = null,
    string RoutingQuestion = "",
    bool Paused = false,
    bool AwaitingCancellation = false)
{
    public bool CanAnswerForm
    {
        get
        {
            if (AwaitingCancellation || Paused || Document is null)
            {
                return false;
            }

            return RoutingQuestion.Length == 0;
        }
    }

    public DialogState? State => Document?.State;

    public string? TemplateId => Document?.TemplateId;

    public string Message => Document?.Message ?? "";

    public ChatOption[] Options
    {
        get
        {
            if (!CanAnswerForm || Document is null)
            {
                return [];
            }

            if (State == DialogState.AwaitingDocument)
            {
                return Document.Candidates.Select(ToTemplateOption).ToArray();
            }

            if (State == DialogState.CollectingData)
            {
                return Document.Options.Select(label => new ChatOption(label)).ToArray();
            }

            return [];
        }
    }

    public bool IsEmpty => Document is null && RoutingQuestion.Length == 0;

    public static ChatOption ToTemplateOption(TemplateCandidate candidate)
    {
        return new ChatOption(candidate.Title, candidate.Id, candidate.Description);
    }
}