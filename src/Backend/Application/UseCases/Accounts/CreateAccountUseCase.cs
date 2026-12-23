using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.Services;
using VolgaAsk.Domain.ValueObjects.Accounts;

namespace VolgaAsk.Application.UseCases.Accounts;

public sealed class CreateAccountUseCase(
    IAccountRepository accountRepository,
    IAccountReadRepository accountReadRepository,
    IPasswordService passwordService,
    IAccountRegistrationValidator registrationValidator)
{
    public async Task<AccountCreationResult> ExecuteAsync(AccountRegistration input, CancellationToken cancellationToken)
    {
        string? error = registrationValidator.GetValidationError(input);
        if (error is not null)
        {
            return new AccountCreationResult.Invalid(error);
        }

        Account account = Account.Create(input.Login, input.Password, input.Role, passwordService);
        ProfileRegistration profile = new(input.Name, input.Role);
        if (!await accountRepository.TryCreateAccountAsync(account, profile, cancellationToken))
        {
            return new AccountCreationResult.Duplicate();
        }

        AccountSummary summary = await accountReadRepository.GetAccountSummaryAsync(account, cancellationToken);
        return new AccountCreationResult.Created(summary);
    }
}