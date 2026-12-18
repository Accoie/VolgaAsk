namespace VolgaAsk;

public interface IAnswerProvider
{
    IAsyncEnumerable<RagEvent> StreamAnswer(QuestionPlan plan, HistoryEntry[] history, ChatSource[] sources, CancellationToken cancellationToken);
}