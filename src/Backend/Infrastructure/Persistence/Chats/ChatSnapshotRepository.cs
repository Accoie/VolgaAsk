using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class ChatSnapshotRepository(ApplicationDbContext db, ChatSettings settings) : IChatSnapshotRepository
{
    public Task<ChatSnapshot> LoadLockedChatSnapshotAsync(ChatWriteLock writeLock, CancellationToken cancellationToken)
    {
        return db.QueryChatWithWriteLock(writeLock)
            .Select(chat => new ChatSnapshot(
                chat,
                chat.Turns.Where(turn => turn.Kind != QuestionKind.TemplateCatalog &&
                    turn.Kind != QuestionKind.SmallTalk && turn.Kind != QuestionKind.SourceRequest)
                    .OrderByDescending(turn => turn.Id).Take(settings.HistoryLimit)
                    .Select(turn => new ConversationTurn(
                        turn.Id,
                        turn.Question,
                        turn.Answer,
                        turn.AwaitingConfirmation ? null : turn.Kind,
                        turn.ParentTurnId)).ToList(),
                chat.Turns.Max(turn => (long?)turn.Id)))
            .SingleAsync(cancellationToken);
    }
}