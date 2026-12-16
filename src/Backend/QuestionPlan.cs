using System.Text.Json;

namespace VolgaAsk;

internal record ChatReply(string Text, string? Sources = null);

internal record QuestionPlan(string Text, QuestionKind Kind, string SearchQuery);
internal record HistoryEntry(long Id, string Question, string Answer, QuestionKind? Kind, long? ParentTurnId);

internal static class SourceProjection
{
    internal static ChatSource[] ReadSources(string? saved)
    {
        if (string.IsNullOrEmpty(saved))
            return [];
        var sources = JsonSerializer.Deserialize<AnswerSource[]>(saved) ?? [];
        return sources.Where(source => !string.IsNullOrWhiteSpace(source.Title))
            .GroupBy(source => (source.DocumentId, source.Version))
            .Select(group => new ChatSource(group.First().Title,
                group.SelectMany(source => source.Pages).Where(page => page > 0).Distinct().Order().ToArray(),
                Guid.TryParse(group.Key.DocumentId, out var id) ? id : null, group.Key.Version))
            .ToArray();
    }
}

internal record Conversation(HistoryEntry[] Entries, long? ParentId)
{
    internal Conversation For(QuestionKind? kind) =>
        kind is null or QuestionKind.NewQuestion or QuestionKind.SmallTalk or QuestionKind.OutOfScope
            ? new([], null) : this;

    internal static Conversation Latest(HistoryEntry[] history)
    {
        var relevant = history.Where(t => t.Kind is not (QuestionKind.SmallTalk or QuestionKind.SourceRequest)).ToArray();
        var parent = relevant.LastOrDefault();
        if (parent == null || parent.Kind == QuestionKind.OutOfScope) return new([], null);

        var chain = new List<HistoryEntry> { parent };
        while (relevant.FirstOrDefault(t => t.Id == chain[0].ParentTurnId && t.Id < chain[0].Id) is { } prior)
            chain.Insert(0, prior);
        return new(chain.ToArray(), parent.Id);
    }
}
