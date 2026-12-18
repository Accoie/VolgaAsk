using System.Net.Http.Json;
using System.Runtime.CompilerServices;
using System.Text.Json;

using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class RagAnswerClient(HttpClient http) : IAnswerProvider
{
    private const string EventPrefix = "data: ";

    public async IAsyncEnumerable<RagEvent> StreamAnswer(
        QuestionPlan plan,
        HistoryEntry[] history,
        ChatSource[] sources,
        [EnumeratorCancellation] CancellationToken cancellationToken)
    {
        using HttpRequestMessage request = new HttpRequestMessage(HttpMethod.Post, "chat")
        {
            Content = JsonContent.Create(
                new RagRequest(plan.Text, history, plan.SearchQuery, plan.Kind, sources),
                options: ServiceJson.Options),
        };
        using HttpResponseMessage response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellationToken);
        response.EnsureSuccessStatusCode();
        using StreamReader reader = new StreamReader(await response.Content.ReadAsStreamAsync(cancellationToken));
        await foreach (RagEvent item in ReadEvents(reader, cancellationToken))
        {
            yield return item;
        }
    }

    private static async IAsyncEnumerable<RagEvent> ReadEvents(StreamReader reader, [EnumeratorCancellation] CancellationToken cancellationToken)
    {
        while (await reader.ReadLineAsync(cancellationToken) is { } line)
        {
            if (!line.StartsWith(EventPrefix, StringComparison.Ordinal))
            {
                continue;
            }

            RagEvent item = Parse(line);
            yield return item;
            if (item.Type == StreamEventType.Done)
            {
                yield break;
            }
        }

        throw new EndOfStreamException("Оборвался поток RAG.");
    }

    private static RagEvent Parse(string line)
    {
        RagEvent? item = JsonSerializer.Deserialize<RagEvent>(line.AsSpan(EventPrefix.Length), ServiceJson.Options);
        if (item?.Type == StreamEventType.Done)
        {
            return item;
        }

        if (item?.Type == StreamEventType.Error && !string.IsNullOrWhiteSpace(item.Text))
        {
            throw new ChatServiceException(item.Text);
        }

        if (item?.Type != StreamEventType.Token || item.Text is null)
        {
            throw new InvalidDataException("Ошибка потока RAG.");
        }

        return item;
    }
}