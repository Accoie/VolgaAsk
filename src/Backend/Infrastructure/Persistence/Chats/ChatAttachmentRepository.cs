using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Infrastructure.Persistence.Outbox;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class ChatAttachmentRepository(ApplicationDbContext db) : IChatAttachments
{
    public Task<AnswerSource[]?> GetSourcesAsync(Guid owner, Guid chatId, long turnId, CancellationToken cancellationToken)
    {
        return QueryChatTurns(owner, chatId)
            .Where(turn => turn.Id == turnId)
            .Select(turn => turn.Sources)
            .SingleOrDefaultAsync(cancellationToken);
    }

    public async Task<ReviewStatus?> RequestReviewAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken)
    {
        IQueryable<Turn> document = QueryChatTurns(key.Owner, key.Id).Where(turn => turn.FileId == fileId);
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        int claimed = await document.Where(turn => turn.Revision != null &&
                (turn.ReviewState == ReviewState.NotRequested || turn.ReviewState == ReviewState.Failed))
            .ExecuteUpdateAsync(
                update => update
                    .SetProperty(turn => turn.ReviewState, ReviewState.Pending)
                    .SetProperty(turn => turn.Report, (string?)null),
                cancellationToken);
        if (claimed == 0)
        {
            ReviewStatus? existing = await FindReviewAsync(key.Owner, key.Id, fileId, cancellationToken);
            return existing?.State == ReviewState.NotRequested ? null : existing;
        }

        // Заменяем команду атомарно. Запоздалый результат старой попытки не совпадёт по MessageId.
        await db.ReviewOutbox.Where(message => message.ChatId == key.Id && message.FileId == fileId)
            .ExecuteDeleteAsync(cancellationToken);
        Turn turn = await document.SingleAsync(cancellationToken);
        turn.AuthorizeExternalReview();
        db.ReviewOutbox.Add(new ReviewOutboxMessage { Turn = turn, ChatId = key.Id, FileId = fileId });
        await db.SaveChangesAsync(cancellationToken);
        await transaction.CommitAsync(cancellationToken);
        return new ReviewStatus(turn.ReviewState, turn.Report);
    }

    public Task<ReviewStatus?> FindReviewAsync(Guid owner, Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        return QueryChatTurns(owner, chatId)
            .Where(turn => turn.FileId == fileId)
            .Select(turn => new ReviewStatus(turn.ReviewState, turn.Report))
            .SingleOrDefaultAsync(cancellationToken);
    }

    public Task<string?> FindTitleAsync(Guid owner, Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        return QueryChatTurns(owner, chatId)
            .Where(turn => turn.FileId == fileId)
            .Select(turn => turn.DocumentTitle ?? "")
            .SingleOrDefaultAsync(cancellationToken);
    }

    private IQueryable<Turn> QueryChatTurns(Guid owner, Guid chatId)
    {
        return db.Turns.Where(turn => turn.ChatId == chatId && db.Chats.Any(chat => chat.Id == chatId && chat.OwnerId == owner));
    }
}