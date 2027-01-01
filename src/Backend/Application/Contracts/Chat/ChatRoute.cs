using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Contracts.Chat;

public abstract record ChatRoute(ChatDraft Draft, QuestionKind? TurnKind)
{
    public virtual QuestionKind ContextKind => TurnKind ?? QuestionKind.NewQuestion;
}