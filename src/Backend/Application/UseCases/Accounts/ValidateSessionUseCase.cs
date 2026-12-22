using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Application.Services.Accounts;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class ValidateSessionUseCase(IAccountReadRepository accountReadRepository, CurrentAccountContext currentAccount)
{
    public async Task<AccountSession?> ExecuteAsync(AccountSessionKey key, AccountType type, CancellationToken cancellationToken)
    {
        AccountSummary? account = await accountReadRepository.FindActiveSessionAsync(key, type, cancellationToken);
        if (account is null)
        {
            // После смены роли тип профиля в cookie может устареть.
            AccountType alternateAccountType = type == AccountType.Student ? AccountType.Employee : AccountType.Student;
            account = await accountReadRepository.FindActiveSessionAsync(key, alternateAccountType, cancellationToken);
        }

        currentAccount.SetValidatedAccount(account);
        if (account is null)
        {
            return null;
        }

        return new AccountSession(account, key.Version);
    }
}