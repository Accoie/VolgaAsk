using System.Text;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Services.Chats;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Chats;

public sealed class StreamAnswerUseCase(IQuestionAnswerProvider answerProvider, IChatAttachmentRepository chatAttachmentRepository)
{
    public async Task<ChatReply> ExecuteAsync(
        AnswerGenerationContext context,
        IChatResponseStream responseStream,
        CancellationToken cancellationToken)
    {
        ChatRoute route = context.Route;
        if (route.Question is not { } plan)
        {
            if (string.IsNullOrWhiteSpace(route.Answer))
            {
                throw new InvalidOperationException("Отсутствует ответ на действие чата.");
            }

            return new ChatReply(route.Answer);
        }

        bool shouldReuseSources = plan.Kind is QuestionKind.Explanation or QuestionKind.SourceRequest;
        AnswerSource[]? sources = null;
        if (shouldReuseSources && context.ParentTurnId is long parentTurnId)
        {
            sources = await chatAttachmentRepository.FindAnswerSourcesAsync(context.Chat, parentTurnId, cancellationToken);
        }

        ChatSource[] references = AnswerSourceGrouper.GroupByDocument(sources);

        AnswerRequest request = new(plan, context.History, references);
        IAsyncEnumerable<RagEvent> events = answerProvider.StreamAnswer(request, cancellationToken);
        ChatReply reply = await StreamAndCollectAnswerAsync(events, responseStream, cancellationToken);
        if (shouldReuseSources)
        {
            return reply with { Sources = sources };
        }

        return reply;
    }

    private static async Task<ChatReply> StreamAndCollectAnswerAsync(IAsyncEnumerable<RagEvent> events, IChatResponseStream responseStream, CancellationToken cancellationToken)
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
            await responseStream.WriteAsync(item.Text, cancellationToken);
        }

        string text = answer.ToString();
        if (string.IsNullOrWhiteSpace(text))
        {
            throw new InvalidDataException("RAG вернул пустой ответ.");
        }

        return new(text, sources);
    }
}