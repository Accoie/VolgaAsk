using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class ChangeAccountAccessUseCase(IAccountRepository accountRepository)
{
    public async Task<AccountAccessChangeResult> ExecuteAsync(Guid administratorId, Guid targetAccountId, bool isActive, CancellationToken cancellationToken)
    {
        if (administratorId == targetAccountId)
        {
            return AccountAccessChangeResult.SelfBlock;
        }

        await using IAccountAccessTransaction transaction = await accountRepository.BeginAccessChangeAsync(cancellationToken);
        Account? account = await accountRepository.FindByIdAsync(targetAccountId, cancellationToken);
        if (account is null)
        {
            return AccountAccessChangeResult.Missing;
        }

        account.SetActive(isActive);
        return await transaction.CommitAccessChangeAsync(administratorId, account, null, cancellationToken);
    }
}