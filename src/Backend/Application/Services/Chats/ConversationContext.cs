using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Services.Chats;

public record ConversationContext(ConversationTurn[] Turns, long? ParentTurnId)
{
    public ConversationContext SelectContextFor(QuestionKind? kind)
    {
        bool startsTopic = kind is null or QuestionKind.NewQuestion or QuestionKind.SmallTalk or QuestionKind.OutOfScope;
        if (startsTopic)
        {
            return new ConversationContext([], null);
        }

        return this;
    }

    public static ConversationContext SelectLatestTopic(List<ConversationTurn> turnsNewestFirst, int characterLimit)
    {
        ConversationTurn? latestTurn = turnsNewestFirst.FirstOrDefault();
        if (latestTurn == null || latestTurn.Kind == QuestionKind.OutOfScope)
        {
            return new([], null);
        }

        long parentTurnId = latestTurn.Id;
        long? expectedTurnId = parentTurnId;
        List<ConversationTurn> topicTurns = [];
        foreach (ConversationTurn entry in turnsNewestFirst)
        {
            if (entry.Kind == null || characterLimit <= 0)
            {
                break;
            }

            if (entry.Id != expectedTurnId)
            {
                continue;
            }

            ConversationTurn turn = TrimToCharacterLimit(entry, characterLimit);
            topicTurns.Add(turn);
            characterLimit -= turn.Question.Length + turn.Answer.Length;
            expectedTurnId = entry.ParentTurnId;
            if (expectedTurnId == null)
            {
                break;
            }
        }

        topicTurns.Reverse();
        return new ConversationContext(topicTurns.ToArray(), topicTurns.Count == 0 ? null : parentTurnId);
    }

    private static ConversationTurn TrimToCharacterLimit(ConversationTurn entry, int remaining)
    {
        string question = TruncateWithoutSplittingSurrogatePair(entry.Question, remaining);
        string answer = TruncateWithoutSplittingSurrogatePair(entry.Answer, remaining - question.Length);
        return entry with { Question = question, Answer = answer };
    }

    private static string TruncateWithoutSplittingSurrogatePair(string text, int limit)
    {
        if (text.Length <= limit)
        {
            return text;
        }

        if (limit > 0 && char.IsHighSurrogate(text[limit - 1]))
        {
            limit--;
        }

        return text[..limit];
    }
}