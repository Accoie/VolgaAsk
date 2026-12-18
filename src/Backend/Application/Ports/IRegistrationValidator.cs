namespace VolgaAsk;

public interface IRegistrationValidator
{
    string? GetValidationError(Registration input);
}