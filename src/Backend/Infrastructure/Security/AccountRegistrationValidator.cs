using FluentValidation;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Rules;

namespace VolgaAsk.Infrastructure.Security;

public sealed class AccountRegistrationValidator : AbstractValidator<AccountRegistration>, IAccountRegistrationValidator
{
    private const int MinLoginLength = 3;
    private const int MaxLoginLength = 64;
    private const int MinPasswordLength = 10;
    private const string LoginPattern = @"^[a-zA-Z0-9_.-]+\z";

    public AccountRegistrationValidator()
    {
        string loginError = $"Логин должен содержать от {MinLoginLength} до {MaxLoginLength} латинских букв, цифр или символов . _ -";
        RuleFor(registration => registration.Login)
            .Cascade(CascadeMode.Stop)
            .NotEmpty().WithMessage(loginError)
            .Length(MinLoginLength, MaxLoginLength).WithMessage(loginError)
            .Matches(LoginPattern).WithMessage(loginError);
        RuleFor(registration => registration.Login).Must(StudentLogin.IsValid)
            .When(registration => registration.Role == Role.Student)
            .WithMessage(StudentLogin.Error);
        RuleFor(registration => registration.Name).NotEmpty().MaximumLength(ProfileLimits.MaxFirstNameLength)
            .WithMessage("Введите имя длиной до {MaxLength} символов.");
        RuleFor(registration => registration.Password).NotEmpty().Length(MinPasswordLength, Account.MaxPasswordLengthCharacters)
            .WithMessage("Длина пароля должна быть от {MinLength} до {MaxLength} символов.");
    }

    public string? GetValidationError(AccountRegistration input)
    {
        FluentValidation.Results.ValidationResult validation = Validate(input);
        return validation.IsValid ? null : string.Join(" ", validation.Errors.Select(error => error.ErrorMessage));
    }
}