using Microsoft.EntityFrameworkCore;

using Moq;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.UseCases.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Services;
using VolgaAsk.Domain.ValueObjects.Accounts;
using VolgaAsk.Infrastructure.Persistence;
using VolgaAsk.Infrastructure.Persistence.Accounts;

using Xunit;

namespace VolgaAsk.Backend.Tests;

[Collection(nameof(PostgresTestDatabase))]
public sealed class AccountConcurrencyTests
{
    [PostgresFact]
    public async Task ChangeAccessAsync_WhenAdministratorsBlockEachOther_SerializesAccessChanges()
    {
        await using ApplicationDbContext db = PostgresTestDatabase.CreateContext();
        await db.Database.EnsureCreatedAsync();
        Guid first = await CreateAdministratorAsync(db);
        Guid second = await CreateAdministratorAsync(db);
        try
        {
            AccountAccessChangeResult[] results = await Task.WhenAll(
                BlockAsync(first, second),
                BlockAsync(second, first));

            Assert.Contains(AccountAccessChangeResult.Applied, results);
            Assert.Contains(AccountAccessChangeResult.Revoked, results);
            Guid[] ids = [first, second];
            Assert.Equal(1, await db.Accounts.CountAsync(account => ids.Contains(account.Id) && account.IsActive));
        }
        finally
        {
            await db.Accounts.Where(account => account.Id == first || account.Id == second).ExecuteDeleteAsync();
        }
    }

    private static async Task<Guid> CreateAdministratorAsync(ApplicationDbContext db)
    {
        Mock<IPasswordService> hasher = new();
        hasher.Setup(service => service.HashPassword(It.IsAny<Account>(), It.IsAny<string>())).Returns("test");
        Account account = Account.Create(Guid.NewGuid().ToString("N"), "test", Role.Admin, hasher.Object);
        AccountRepository repository = new(db, new AccountProfileWriter(db));
        ProfileRegistration profile = new("Admin", Role.Admin);
        Assert.True(await repository.TryCreateAccountAsync(account, profile, default));
        return account.Id;
    }

    private static async Task<AccountAccessChangeResult> BlockAsync(Guid administrator, Guid target)
    {
        await using ApplicationDbContext db = PostgresTestDatabase.CreateContext();
        AccountRepository repository = new(db, new AccountProfileWriter(db));
        ChangeAccountAccessUseCase changeAccess = new(repository);
        AccountChangeTarget change = new(administrator, target);
        using CancellationTokenSource timeout = new(TimeSpan.FromSeconds(10));
        return await changeAccess.ExecuteAsync(change, false, timeout.Token);
    }
}