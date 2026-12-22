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
        Guid ownerId,
        Guid chatId,
        long turnId,
        CancellationToken cancellationToken)
    {
        return QueryOwnedChatTurns(ownerId, chatId)
            .Where(turn => turn.Id == turnId)
            .Select(turn => turn.Sources)
            .SingleOrDefaultAsync(cancellationToken);
    }

    public async Task<DocumentReviewStatus?> EnqueueReviewIfNeededAsync(
        ChatKey key,
        Guid fileId,
        CancellationToken cancellationToken)
    {
        IQueryable<Turn> documentTurn = QueryOwnedChatTurns(key.OwnerId, key.ChatId).Where(turn => turn.FileId == fileId);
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
            DocumentReviewStatus? existingReview = await FindDocumentReviewAsync(key.OwnerId, key.ChatId, fileId, cancellationToken);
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
        Guid ownerId,
        Guid chatId,
        Guid fileId,
        CancellationToken cancellationToken)
    {
        return QueryOwnedChatTurns(ownerId, chatId)
            .Where(turn => turn.FileId == fileId)
            .Select(turn => new DocumentReviewStatus(turn.ReviewState, turn.Report))
            .SingleOrDefaultAsync(cancellationToken);
    }

    public Task<string?> FindDocumentTitleAsync(Guid ownerId, Guid chatId, Guid fileId, CancellationToken cancellationToken)
    {
        return QueryOwnedChatTurns(ownerId, chatId)
            .Where(turn => turn.FileId == fileId)
            .Select(turn => turn.DocumentTitle ?? "")
            .SingleOrDefaultAsync(cancellationToken);
    }

    private IQueryable<Turn> QueryOwnedChatTurns(Guid ownerId, Guid chatId)
    {
        return db.Turns.Where(turn => turn.ChatId == chatId && db.Chats.Any(chat => chat.Id == chatId && chat.OwnerId == ownerId));
    }
}