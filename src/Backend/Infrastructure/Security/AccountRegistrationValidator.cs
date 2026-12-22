using FluentValidation;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Rules;

namespace VolgaAsk.Infrastructure.Security;

public sealed class AccountRegistrationValidator : AbstractValidator<AccountRegistration>, IAccountRegistrationValidator
{
    public AccountRegistrationValidator()
    {
        RuleFor(registration => registration.Login).NotEmpty().Matches("^[a-zA-Z0-9_.-]{3,64}\\z")
            .WithMessage("Логин должен содержать от 3 до 64 латинских букв, цифр или символов . _ -");
        RuleFor(registration => registration.Login).Must(StudentLogin.IsValid)
            .When(registration => registration.Role == Role.Student)
            .WithMessage(StudentLogin.Error);
        RuleFor(registration => registration.Name).NotEmpty().MaximumLength(80)
            .WithMessage("Введите имя длиной до 80 символов.");
        RuleFor(registration => registration.Password).NotEmpty().Length(10, Account.MaxPasswordLengthCharacters)
            .WithMessage("Длина пароля должна быть от 10 до 128 символов.");
    }

    public string? GetValidationError(AccountRegistration input)
    {
        FluentValidation.Results.ValidationResult validation = Validate(input);
        return validation.IsValid ? null : string.Join(" ", validation.Errors.Select(error => error.ErrorMessage));
    }
}