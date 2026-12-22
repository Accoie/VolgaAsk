using Moq;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Application.Services.Accounts;
using VolgaAsk.Application.UseCases.Accounts;
using VolgaAsk.Domain.Enums;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class ValidateSessionUseCaseTests
{
    [Fact]
    public async Task ExecuteAsync_WhenAccountTypeChanges_LoadsCurrentProfile()
    {
        AccountSessionKey key = new(Guid.NewGuid(), 2);
        AccountSummary employee = new(key.AccountId, "user", "User", Role.Employee, true, "U");
        Mock<IAccountReadRepository> accountReadRepository = new();
        accountReadRepository.Setup(repository => repository.FindActiveSessionAsync(key, AccountType.Employee, default)).ReturnsAsync(employee);
        CurrentAccountContext currentAccount = new();
        ValidateSessionUseCase validate = new(accountReadRepository.Object, currentAccount);

        AccountSession? session = await validate.ExecuteAsync(key, AccountType.Student, default);

        Assert.Equal(new AccountSession(employee, key.Version), session);
        Assert.Equal(employee, currentAccount.GetRequiredAccount(key.AccountId));
        Assert.Throws<InvalidOperationException>(() => currentAccount.GetRequiredAccount(Guid.NewGuid()));
    }

    [Fact]
    public async Task ExecuteAsync_WhenSessionExpires_ClearsCurrentAccount()
    {
        AccountSessionKey key = new(Guid.NewGuid(), 1);
        AccountSummary student = new(key.AccountId, "user", "User", Role.Student, true, "U");
        Mock<IAccountReadRepository> accountReadRepository = new();
        accountReadRepository.Setup(repository => repository.FindActiveSessionAsync(key, AccountType.Student, default)).ReturnsAsync(student);
        CurrentAccountContext currentAccount = new();
        ValidateSessionUseCase validate = new(accountReadRepository.Object, currentAccount);
        await validate.ExecuteAsync(key, AccountType.Student, default);

        AccountSession? session = await validate.ExecuteAsync(key with { Version = 0 }, AccountType.Student, default);

        Assert.Null(session);
        Assert.Throws<InvalidOperationException>(() => currentAccount.GetRequiredAccount(key.AccountId));
    }
}