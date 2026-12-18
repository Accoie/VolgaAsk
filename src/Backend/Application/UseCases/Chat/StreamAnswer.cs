using System.Text;

namespace VolgaAsk;

public sealed class StreamAnswer(IAnswerProvider rag, IChatAttachments attachments)
{
    public async Task<ChatReply> ResolveAsync(ChatRoute route, AnswerContext context, IChatOutput output, CancellationToken cancellationToken)
    {
        if (route.Question is not { } plan)
        {
            if (string.IsNullOrWhiteSpace(route.Answer))
            {
                throw new InvalidOperationException("Отсутствует ответ на действие чата.");
            }

            return new ChatReply(route.Answer);
        }

        bool reuse = plan.Kind is QuestionKind.Explanation or QuestionKind.SourceRequest;
        AnswerSource[]? sources = null;
        if (reuse && context.ParentId is long parentId)
        {
            sources = await attachments.GetSourcesAsync(context.Chat.Owner, context.Chat.Id, parentId, cancellationToken);
        }

        ChatSource[] references = GroupSources.ReadSources(sources);

        IAsyncEnumerable<RagEvent> events = rag.StreamAnswer(plan, context.History, references, cancellationToken);
        ChatReply reply = await CollectAsync(events, output, cancellationToken);
        if (reuse)
        {
            return reply with { Sources = sources };
        }

        return reply;
    }

    private static async Task<ChatReply> CollectAsync(IAsyncEnumerable<RagEvent> events, IChatOutput output, CancellationToken cancellationToken)
    {
        StringBuilder answer = new();
        AnswerSource[]? sources = null;
        await foreach (RagEvent item in events)
        {
            if (item.Type == StreamEventType.Done)
            {
                sources = item.Sources is { Length: > 0 } ? item.Sources : null;
                break;
            }

            answer.Append(item.Text);
            await output.WriteAsync(item.Text, cancellationToken);
        }

        string text = answer.ToString();
        if (string.IsNullOrWhiteSpace(text))
        {
            throw new InvalidDataException("RAG вернул пустой ответ.");
        }

        return new(text, sources);
    }
}