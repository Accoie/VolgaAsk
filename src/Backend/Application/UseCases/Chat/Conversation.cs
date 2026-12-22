namespace VolgaAsk;

public record Conversation(HistoryEntry[] Entries, long? ParentId)
{
    public Conversation SelectContextFor(QuestionKind? kind)
    {
        bool startsTopic = kind is null or QuestionKind.NewQuestion or QuestionKind.SmallTalk or QuestionKind.OutOfScope;
        if (startsTopic)
        {
            return new Conversation([], null);
        }

        return this;
    }

    public static Conversation GetLatestTopic(List<HistoryEntry> newestFirst, int characterLimit)
    {
        HistoryEntry? parent = newestFirst.FirstOrDefault();
        if (parent == null || parent.Kind == QuestionKind.OutOfScope)
        {
            return new([], null);
        }

        long parentId = parent.Id;
        long? expectedId = parentId;
        List<HistoryEntry> chain = [];
        foreach (HistoryEntry entry in newestFirst)
        {
            if (entry.Kind == null || characterLimit <= 0)
            {
                break;
            }

            if (entry.Id != expectedId)
            {
                continue;
            }

            HistoryEntry turn = FitToBudget(entry, characterLimit);
            chain.Add(turn);
            characterLimit -= turn.Question.Length + turn.Answer.Length;
            expectedId = entry.ParentTurnId;
            if (expectedId == null)
            {
                break;
            }
        }

        chain.Reverse();
        return new Conversation(chain.ToArray(), chain.Count == 0 ? null : parentId);
    }

    private static HistoryEntry FitToBudget(HistoryEntry entry, int remaining)
    {
        string question = Truncate(entry.Question, remaining);
        string answer = Truncate(entry.Answer, remaining - question.Length);
        return entry with { Question = question, Answer = answer };
    }

    private static string Truncate(string text, int limit)
    {
        if (text.Length <= limit)
        {
            return text;
        }

        if (limit > 0 && char.IsHighSurrogate(text[limit - 1]))
        {
            limit--;
        }

        return text[..limit];
    }
}