using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Chats;

public interface IQuestionAnswerProvider
{
    IAsyncEnumerable<RagEvent> StreamAnswer(AnswerRequest input, CancellationToken cancellationToken);
}