using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Services.Chats;

public record ConversationContext(ConversationTurn[] Turns, long? ParentTurnId)
{
    public ConversationContext SelectContextFor(QuestionKind questionKind)
    {
        return questionKind switch
        {
            QuestionKind.FollowUp or QuestionKind.Explanation or QuestionKind.SourceRequest or QuestionKind.Verification => this,
            _ => new ConversationContext([], null),
        };
    }

    public static ConversationContext SelectLatestTopic(List<ConversationTurn> turnsNewestFirst, int characterLimit)
    {
        ConversationTurn? latestTurn = turnsNewestFirst.FirstOrDefault();
        if (latestTurn == null)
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

            // Старые чаты могут содержать тип реплики, удалённый из контракта Core.
            topicTurns.Add(Enum.IsDefined(entry.Kind.Value) ? turn : turn with { Kind = QuestionKind.Conversation });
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