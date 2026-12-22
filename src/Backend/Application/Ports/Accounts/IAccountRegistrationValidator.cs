using VolgaAsk.Application.Contracts.Accounts;

namespace VolgaAsk.Application.Ports.Accounts;

public interface IAccountRegistrationValidator
{
    string? GetValidationError(AccountRegistration input);
}