using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Chats;

public interface IQuestionAnswerProvider
{
    IAsyncEnumerable<RagEvent> StreamAnswer(QuestionAnswerPlan plan, ConversationTurn[] history, ChatSource[] sources, CancellationToken cancellationToken);
}