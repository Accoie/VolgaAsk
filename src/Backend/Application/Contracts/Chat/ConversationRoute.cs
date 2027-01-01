using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

/// <summary>Сохраняет тему диалога отдельно от признака продолжения предыдущего вопроса.</summary>
public sealed record ConversationRoute : ChatRoute
{
    public ConversationRoute(ChatDraft draft, QuestionKind questionKind)
        : base(draft, questionKind == QuestionKind.SmallTalk ? QuestionKind.SmallTalk : QuestionKind.Conversation)
    {
        ContextKind = questionKind;
    }

    public override QuestionKind ContextKind { get; }
}