using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Accounts;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class ChangeAccountAccessUseCase(IAccountRepository accountRepository)
{
    public async Task<AccountAccessChangeResult> ExecuteAsync(AccountChangeTarget target, bool isActive, CancellationToken cancellationToken)
    {
        if (target.AdministratorId == target.AccountId)
        {
            return AccountAccessChangeResult.SelfBlock;
        }

        await using IAccountAccessTransaction transaction = await accountRepository.BeginAccessChangeAsync(cancellationToken);
        Account? account = await accountRepository.FindByIdAsync(target.AccountId, cancellationToken);
        if (account is null)
        {
            return AccountAccessChangeResult.Missing;
        }

        account.SetActive(isActive);
        AccountAccessChange change = new(target.AdministratorId, account);
        return await transaction.CommitAccessChangeAsync(change, cancellationToken);
    }
}