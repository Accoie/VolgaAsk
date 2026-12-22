using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Services.Chats;

public static class AnswerSourceGrouper
{
    public static ChatSource[] GroupByDocument(AnswerSource[]? sources)
    {
        if (sources is null)
        {
            return [];
        }

        List<ChatSource> result = [];
        IEnumerable<AnswerSource> named = sources.Where(source => !string.IsNullOrWhiteSpace(source.Title));
        foreach (IGrouping<SourceKey, AnswerSource> group in named.GroupBy(SourceKey.Create))
        {
            Guid? documentId = Guid.TryParse(group.Key.DocumentId, out Guid id) ? id : null;
            int[] pages = group.SelectMany(source => source.Pages).Where(page => page > 0).Distinct().Order().ToArray();
            result.Add(new ChatSource(group.First().Title, pages, documentId));
        }

        return result.ToArray();
    }

    private sealed record SourceKey(string DocumentId, string? Version)
    {
        public static SourceKey Create(AnswerSource source)
        {
            return new SourceKey(source.DocumentId, source.Version);
        }
    }
}