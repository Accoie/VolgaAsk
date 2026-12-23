using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Infrastructure.Persistence.Outbox;

namespace VolgaAsk.Infrastructure.Persistence.Chats;

public sealed class ChatAttachmentRepository(ApplicationDbContext db) : IChatAttachmentRepository
{
    public Task<AnswerSource[]?> FindAnswerSourcesAsync(
        ChatKey key,
        long turnId,
        CancellationToken cancellationToken)
    {
        return QueryOwnedChatTurns(key)
            .Where(turn => turn.Id == turnId)
            .Select(turn => turn.Sources)
            .SingleOrDefaultAsync(cancellationToken);
    }

    public async Task<DocumentReviewStatus?> EnqueueReviewIfNeededAsync(
        ChatKey key,
        Guid fileId,
        CancellationToken cancellationToken)
    {
        IQueryable<Turn> documentTurn = QueryOwnedChatTurns(key).Where(turn => turn.FileId == fileId);
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        int queuedReviewCount = await documentTurn.Where(turn => turn.Revision != null &&
                (turn.ReviewState == ReviewState.NotRequested || turn.ReviewState == ReviewState.Failed))
            .ExecuteUpdateAsync(
                update => update
                    .SetProperty(turn => turn.ReviewState, ReviewState.Pending)
                    .SetProperty(turn => turn.Report, (string?)null),
                cancellationToken);
        if (queuedReviewCount == 0)
        {
            DocumentReviewStatus? existingReview = await FindDocumentReviewAsync(key, fileId, cancellationToken);
            return existingReview?.State == ReviewState.NotRequested ? null : existingReview;
        }

        // Заменяем команду атомарно. Запоздалый результат старой попытки не совпадёт по MessageId.
        await db.ReviewOutbox.Where(message => message.ChatId == key.ChatId && message.FileId == fileId)
            .ExecuteDeleteAsync(cancellationToken);
        Turn turn = await documentTurn.SingleAsync(cancellationToken);
        turn.AuthorizeExternalReview();
        db.ReviewOutbox.Add(new ReviewOutboxMessage { Turn = turn, ChatId = key.ChatId, FileId = fileId });
        await db.SaveChangesAsync(cancellationToken);
        await transaction.CommitAsync(cancellationToken);
        return new DocumentReviewStatus(turn.ReviewState, turn.Report);
    }

    public Task<DocumentReviewStatus?> FindDocumentReviewAsync(
        ChatKey key,
        Guid fileId,
        CancellationToken cancellationToken)
    {
        return QueryOwnedChatTurns(key)
            .Where(turn => turn.FileId == fileId)
            .Select(turn => new DocumentReviewStatus(turn.ReviewState, turn.Report))
            .SingleOrDefaultAsync(cancellationToken);
    }

    public Task<string?> FindDocumentTitleAsync(ChatKey key, Guid fileId, CancellationToken cancellationToken)
    {
        return QueryOwnedChatTurns(key)
            .Where(turn => turn.FileId == fileId)
            .Select(turn => turn.DocumentTitle ?? "")
            .SingleOrDefaultAsync(cancellationToken);
    }

    private IQueryable<Turn> QueryOwnedChatTurns(ChatKey key)
    {
        IQueryable<Chat> ownedChats = db.QueryOwnedChats(key.OwnerId);
        return db.Turns.Where(turn => turn.ChatId == key.ChatId)
            .Where(turn => ownedChats.Any(chat => chat.Id == turn.ChatId));
    }
}