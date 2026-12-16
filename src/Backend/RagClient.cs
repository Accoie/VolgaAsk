using System.Runtime.CompilerServices;
using System.Text.Json;

namespace VolgaAsk;

public sealed class RagException(string message) : Exception(message);

public sealed class RagClient(HttpClient http)
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    internal async IAsyncEnumerable<RagEvent> Answer(QuestionPlan plan, HistoryEntry[] history, ChatSource[] sources,
        [EnumeratorCancellation] CancellationToken ct)
    {
        using var request = new HttpRequestMessage(HttpMethod.Post, "chat")
        {
            Content = JsonContent.Create(new
            {
                question = plan.Text, history, search_query = plan.SearchQuery,
                kind = plan.Kind, sources
            }, options: Documents.JsonOptions)
        };
        using var response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, ct);
        response.EnsureSuccessStatusCode();
        using var reader = new StreamReader(await response.Content.ReadAsStreamAsync(ct));
        while (await reader.ReadLineAsync(ct) is { } line)
        {
            if (!line.StartsWith("data: ", StringComparison.Ordinal))
                continue;
            var item = JsonSerializer.Deserialize<RagEvent>(line.AsSpan(6), Json);
            if (item?.Type == "done")
            {
                yield return item;
                yield break;
            }
            if (item?.Type == "error" && !string.IsNullOrWhiteSpace(item.Text))
                throw new RagException(item.Text);
            if (item?.Type != "token" || item.Text is null)
                throw new InvalidDataException("Ошибка потока RAG.");
            yield return item;
        }
        throw new EndOfStreamException("Оборвался поток RAG.");
    }
}
