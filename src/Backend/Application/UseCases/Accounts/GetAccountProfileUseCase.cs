using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Application.Services.Accounts;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class GetAccountProfileUseCase(IAccountReadRepository accountReadRepository, CurrentAccountContext currentAccount)
{
    public Task<UserProfile> ExecuteAsync(Guid accountId, CancellationToken cancellationToken)
    {
        return accountReadRepository.GetAccountProfileAsync(currentAccount.GetRequiredAccount(accountId), cancellationToken);
    }
}