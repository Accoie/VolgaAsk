using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.Rules;
using VolgaAsk.Domain.ValueObjects.Accounts;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class ChangeAccountRoleUseCase(IAccountRepository accountRepository)
{
    public async Task<AccountAccessChangeResult> ExecuteAsync(AccountChangeTarget target, Role role, CancellationToken cancellationToken)
    {
        await using IAccountAccessTransaction transaction = await accountRepository.BeginAccessChangeAsync(cancellationToken);
        Account? account = await accountRepository.FindByIdAsync(target.AccountId, cancellationToken);
        if (account is null)
        {
            return AccountAccessChangeResult.Missing;
        }

        if (role == Role.Student && !StudentLogin.IsValid(account.Login))
        {
            return AccountAccessChangeResult.InvalidStudentLogin;
        }

        if (!account.ChangeRole(target.AdministratorId, role))
        {
            return AccountAccessChangeResult.SelfDemotion;
        }

        AccountAccessChange change = new(target.AdministratorId, account, role);
        return await transaction.CommitAccessChangeAsync(change, cancellationToken);
    }
}