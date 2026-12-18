namespace VolgaAsk;

public sealed record RoutingContext(ChatKey Chat, Ask Input, ChatDraft Draft, Guid? PreviousFileId, HistoryEntry[] History)
{
    public string BuildQuestionWithTopic(string topic)
    {
        if (Input.Choice.HasValue)
        {
            return Draft.RoutingQuestion;
        }

        string question = Input.Question;
        if (Draft.RoutingQuestion.Length > 0)
        {
            topic = Draft.RoutingQuestion;
        }

        int available = Ask.MaxQuestionLength - question.Length - 1;
        bool needsTopic = topic.Length > 0 && !question.Contains(topic, StringComparison.OrdinalIgnoreCase);
        if (!needsTopic || available <= 0)
        {
            return question;
        }

        return topic[..Math.Min(topic.Length, available)] + "\n" + question;
    }
}