using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.Rules;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class ChangeAccountRoleUseCase(IAccountRepository accountRepository)
{
    public async Task<AccountAccessChangeResult> ExecuteAsync(Guid administratorId, Guid targetAccountId, Role role, CancellationToken cancellationToken)
    {
        await using IAccountAccessTransaction transaction = await accountRepository.BeginAccessChangeAsync(cancellationToken);
        Account? account = await accountRepository.FindByIdAsync(targetAccountId, cancellationToken);
        if (account is null)
        {
            return AccountAccessChangeResult.Missing;
        }

        if (role == Role.Student && !StudentLogin.IsValid(account.Login))
        {
            return AccountAccessChangeResult.InvalidStudentLogin;
        }

        if (!account.ChangeRole(administratorId, role))
        {
            return AccountAccessChangeResult.SelfDemotion;
        }

        return await transaction.CommitAccessChangeAsync(administratorId, account, role, cancellationToken);
    }
}