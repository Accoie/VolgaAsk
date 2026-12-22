using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed record MessageRoutingContext(
    ChatKey Chat,
    SendMessageCommand Command,
    ChatDraft Draft,
    Guid? ActiveFileId,
    ConversationTurn[] History)
{
    public string BuildQuestionWithTopic(string topic)
    {
        if (Command.Choice.HasValue)
        {
            return Draft.RoutingQuestion;
        }

        string question = Command.Question;
        if (Draft.RoutingQuestion.Length > 0)
        {
            topic = Draft.RoutingQuestion;
        }

        int remainingCharacters = SendMessageCommand.MaxQuestionLengthCharacters - question.Length - 1;
        bool needsTopic = topic.Length > 0 && !question.Contains(topic, StringComparison.OrdinalIgnoreCase);
        if (!needsTopic || remainingCharacters <= 0)
        {
            return question;
        }

        return topic[..Math.Min(topic.Length, remainingCharacters)] + "\n" + question;
    }
}