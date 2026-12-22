using System.Net.Http.Json;
using System.Runtime.CompilerServices;
using System.Text.Json;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class QuestionAnswerProvider(HttpClient http) : IQuestionAnswerProvider
{
    private const string EventPrefix = "data: ";

    public async IAsyncEnumerable<RagEvent> StreamAnswer(
        QuestionAnswerPlan plan,
        ConversationTurn[] history,
        ChatSource[] sources,
        [EnumeratorCancellation] CancellationToken cancellationToken)
    {
        using HttpRequestMessage request = new HttpRequestMessage(HttpMethod.Post, "chat")
        {
            Content = JsonContent.Create(
                new RagRequest(plan.Text, history, plan.SearchQuery, plan.Kind, sources),
                options: CoreServiceJson.Options),
        };
        using HttpResponseMessage response = await http.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, cancellationToken);
        response.EnsureSuccessStatusCode();
        using StreamReader reader = new StreamReader(await response.Content.ReadAsStreamAsync(cancellationToken));
        await foreach (RagEvent item in ReadAnswerEvents(reader, cancellationToken))
        {
            yield return item;
        }
    }

    private static async IAsyncEnumerable<RagEvent> ReadAnswerEvents(StreamReader reader, [EnumeratorCancellation] CancellationToken cancellationToken)
    {
        while (await reader.ReadLineAsync(cancellationToken) is { } line)
        {
            if (!line.StartsWith(EventPrefix, StringComparison.Ordinal))
            {
                continue;
            }

            RagEvent item = ParseStreamEvent(line);
            yield return item;
            if (item.Type == StreamEventType.Done)
            {
                yield break;
            }
        }

        throw new EndOfStreamException("Оборвался поток RAG.");
    }

    private static RagEvent ParseStreamEvent(string line)
    {
        RagEvent? item = JsonSerializer.Deserialize<RagEvent>(line.AsSpan(EventPrefix.Length), CoreServiceJson.Options);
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