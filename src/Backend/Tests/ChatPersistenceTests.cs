using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Chats;

using Xunit;

namespace VolgaAsk.Backend.Tests;

[Collection(nameof(PostgresTestDatabase))]
public sealed class ChatPersistenceTests
{
    [PostgresFact]
    public async Task SaveChatChangesAsync_WhenProcessingCompletes_PersistsTurnInHistory()
    {
        await using ApplicationDbContext db = PostgresTestDatabase.CreateContext();
        await db.Database.EnsureCreatedAsync();
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync();
        ChatKey key = await CreateChatAsync(db);
        ChatWriteLock writeLock = new(key, Guid.NewGuid(), DateTime.UtcNow.AddMinutes(1));
        ChatWriteLockRepository chatWriteLockRepository = new(db);
        ChatRepository repository = new(db);
        ChatHistoryRepository chatHistoryRepository = new(db);
        ChatSnapshotRepository chatSnapshotRepository = new(db, new ChatSettings());

        ChatOperationResult acquired = await chatWriteLockRepository.AcquireWriteLockAsync(writeLock, default);
        Assert.Equal(ChatOperationResult.Completed, acquired);
        ChatSnapshot snapshot = await chatSnapshotRepository.LoadLockedChatSnapshotAsync(writeLock, default);
        TurnContent content = new("Question", "Answer", null, QuestionKind.NewQuestion, null);
        snapshot.Chat.CompleteTurn(content, null, null, true);
        await repository.SaveChatChangesAsync(default);
        await chatWriteLockRepository.ReleaseWriteLockAsync(writeLock);
        db.ChangeTracker.Clear();

        ChatHistoryPage? page = await chatHistoryRepository.FindChatHistoryAsync(key, new ChatHistoryWindow(), default);
        Assert.NotNull(page);
        Assert.Equal(content.Answer, Assert.Single(page.Turns).Answer);
    }

    [PostgresFact]
    public async Task DeleteChatAsync_WhenAnotherRequestHoldsLock_ReturnsBusyUntilRelease()
    {
        await using ApplicationDbContext db = PostgresTestDatabase.CreateContext();
        await db.Database.EnsureCreatedAsync();
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync();
        ChatKey key = await CreateChatAsync(db);
        ChatWriteLock writeLock = new(key, Guid.NewGuid(), DateTime.UtcNow.AddMinutes(1));
        ChatWriteLockRepository chatWriteLockRepository = new(db);
        ChatRepository repository = new(db);
        await chatWriteLockRepository.AcquireWriteLockAsync(writeLock, default);

        await chatWriteLockRepository.ReleaseWriteLockAsync(writeLock with { Token = Guid.NewGuid() });
        Assert.Equal(ChatOperationResult.Busy, await repository.DeleteChatAsync(key, default));

        await chatWriteLockRepository.ReleaseWriteLockAsync(writeLock);
        Assert.Equal(ChatOperationResult.Completed, await repository.DeleteChatAsync(key, default));
    }

    private static async Task<ChatKey> CreateChatAsync(ApplicationDbContext db)
    {
        Account owner = new();
        owner.ChangeRole(Guid.NewGuid(), Role.Student);
        db.Accounts.Add(owner);
        Chat chat = Chat.Start(owner.Id);
        ChatRepository repository = new(db);
        await repository.AddChatAsync(chat, default);
        db.ChangeTracker.Clear();
        return new ChatKey(owner.Id, chat.Id);
    }
}