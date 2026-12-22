using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.Services;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class SignInAccountUseCase(
    IAccountRepository accountRepository,
    IAccountReadRepository accountReadRepository,
    IPasswordService passwordService)
{
    public async Task<AccountSession?> ExecuteAsync(SignInRequest credentials, CancellationToken cancellationToken)
    {
        Account? account = await accountRepository.FindByLoginAsync(credentials.Login, cancellationToken);
        if (account is null || !account.Authenticate(credentials.Password, passwordService))
        {
            return null;
        }

        await accountRepository.SaveAccountChangesAsync(cancellationToken);
        AccountSummary summary = await accountReadRepository.GetAccountSummaryAsync(account, cancellationToken);
        return new AccountSession(summary, account.SessionVersion);
    }
}