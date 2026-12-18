namespace VolgaAsk;

public sealed class Chat
{
    public const int HistoryLimit = 4;
    private const int HistoryCharacters = 12000;

    public Guid Id { get; private set; } = Guid.NewGuid();

    public Guid OwnerId { get; private set; }

    public string Title { get; private set; } = "Новый чат";

    public DateTime UpdatedAt { get; private set; } = DateTime.UtcNow;

    public List<Turn> Turns { get; private set; } = new();

    public ChatDraft? Draft { get; private set; }

    public Guid? ProcessingToken { get; set; }

    public DateTime? ProcessingUntil { get; set; }

    public static Chat Start(Guid owner)
    {
        return new() { OwnerId = owner };
    }

    public static HistoryEntry[] GetRecentHistory(IEnumerable<HistoryEntry> newestFirst)
    {
        List<HistoryEntry> entries = new List<HistoryEntry>();
        int remaining = HistoryCharacters;
        foreach (HistoryEntry turn in newestFirst)
        {
            if (turn.Kind is null)
            {
                break;
            }

            remaining -= turn.Question.Length + turn.Answer.Length;
            if (remaining < 0)
            {
                break;
            }

            entries.Add(turn);
        }

        entries.Reverse();
        return entries.ToArray();
    }

    public Turn Complete(TurnContent content, ChatDraft? draft, RecordedDocument? step, bool firstMessage)
    {
        if (firstMessage)
        {
            Title = string.Concat(content.Question.EnumerateRunes().Take(64));
        }

        Turn turn = new(Id, content.Question, content.Answer)
        {
            Sources = content.Sources,
            Kind = content.Kind,
            ParentTurnId = content.ParentId,
        };
        Draft = draft;
        if (step != null)
        {
            turn.RecordStep(step, step.FileId);
        }

        Turns.Add(turn);
        UpdatedAt = DateTime.UtcNow;
        return turn;
    }
}