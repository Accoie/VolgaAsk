namespace VolgaAsk;

public sealed class Chat
{
    public Guid Id { get; private set; } = Guid.NewGuid();
    public Guid OwnerId { get; private set; }
    public string Title { get; private set; } = "Новый чат";
    public DateTime UpdatedAt { get; private set; } = DateTime.UtcNow;
    public List<Turn> Turns { get; private set; } = new();
    public string? Draft { get; private set; }

    public static Chat Start(Guid owner) => new() { OwnerId = owner };

    internal const int HistoryLimit = 4;
    private const int HistoryCharacters = 12000;
    [System.ComponentModel.DataAnnotations.ConcurrencyCheck]
    public Guid? ProcessingToken { get; set; }
    public DateTime? ProcessingUntil { get; set; }

    internal HistoryEntry[] RecentHistory()
    {
        var entries = new List<HistoryEntry>();
        var remaining = HistoryCharacters;
        foreach (var turn in Turns.OrderBy(t => t.Id).TakeLast(HistoryLimit).Reverse())
        {
            if (turn.AwaitingConfirmation || turn.Kind is null) break;
            remaining -= turn.Question.Length + turn.Answer.Length;
            if (remaining < 0) break;
            entries.Add(new(turn.Id, turn.Question, turn.Answer, turn.Kind, turn.ParentTurnId));
        }
        entries.Reverse();
        return entries.ToArray();
    }

    internal Turn Complete(string question, string answer, string? draft, DocumentStep? step = null, Guid? fileId = null,
        string? sources = null, QuestionKind? kind = null, long? parent = null)
    {
        if (Turns.Count == 0)
            Title = string.Concat(question.EnumerateRunes().Take(64));
        var turn = new Turn(Id, question, answer) { Sources = sources, Kind = kind, ParentTurnId = parent };
        Draft = draft;
        if (step != null) turn.RecordStep(step, fileId);
        Turns.Add(turn);
        UpdatedAt = DateTime.UtcNow;
        return turn;
    }
}

public sealed class Turn
{
    public QuestionKind? Kind { get; init; }
    public long? ParentTurnId { get; init; }
    public long Id { get; private set; }
    public Guid ChatId { get; private set; }
    public string Question { get; private set; }
    public string Answer { get; private set; }
    public Guid? FileId { get; private set; }
    public string? DocumentTitle { get; private set; }
    public string? Report { get; private set; }
    public bool AwaitingConfirmation { get; private set; }
    [System.Text.Json.Serialization.JsonIgnore]
    [System.ComponentModel.DataAnnotations.Schema.Column(TypeName = "jsonb")]
    public string? Sources { get; init; }
    [System.Text.Json.Serialization.JsonIgnore]
    public string? Revision { get; private set; }

    public void RecordStep(DocumentStep step, Guid? fileId)
    {
        AwaitingConfirmation = step.State == DialogState.AwaitingGenerationConfirmation;
        FileId = fileId;
        DocumentTitle = step.File?.Title;
        if (fileId.HasValue)
        {
            Revision = step.Session.GetRawText();
            Report = string.Empty;
        }
    }

    public Turn(Guid chatId, string question, string answer)
    {
        ChatId = chatId;
        Question = question;
        Answer = answer;
    }
}
