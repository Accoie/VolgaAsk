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

    public static Conversation GetLatestTopic(HistoryEntry[] history)
    {
        HistoryEntry[] relevant = history.Where(t => t.Kind is not (QuestionKind.SmallTalk or QuestionKind.SourceRequest)).ToArray();
        HistoryEntry? parent = relevant.LastOrDefault();
        if (parent == null || parent.Kind == QuestionKind.OutOfScope)
        {
            return new([], null);
        }

        List<HistoryEntry> chain = new List<HistoryEntry> { parent };
        foreach (HistoryEntry entry in relevant.Reverse())
        {
            if (entry.Id == parent.ParentTurnId && entry.Id < parent.Id)
            {
                chain.Insert(0, entry);
                parent = entry;
            }
        }

        return new Conversation(chain.ToArray(), chain[^1].Id);
    }
}