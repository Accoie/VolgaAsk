using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class SearchAccountsUseCase(IAccountReadRepository accountReadRepository)
{
    public Task<AccountPage> ExecuteAsync(AccountSearchCriteria search, CancellationToken cancellationToken)
    {
        return accountReadRepository.SearchAccountsAsync(search, cancellationToken);
    }
}