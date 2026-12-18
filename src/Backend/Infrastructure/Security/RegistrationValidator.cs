using FluentValidation;

namespace VolgaAsk.Infrastructure.Security;

public sealed class RegistrationValidator : AbstractValidator<Registration>, IRegistrationValidator
{
    public RegistrationValidator()
    {
        RuleFor(x => x.Login).NotEmpty().Matches("^[a-zA-Z0-9_.-]{3,64}\\z")
            .WithMessage("Логин должен содержать от 3 до 64 латинских букв, цифр или символов . _ -");
        RuleFor(x => x.Login).Must(StudentLogin.IsValid)
            .When(x => x.Role == Role.Student)
            .WithMessage(StudentLogin.Error);
        RuleFor(x => x.Name).NotEmpty().MaximumLength(80)
            .WithMessage("Введите имя длиной до 80 символов.");
        RuleFor(x => x.Password).NotEmpty().Length(10, Account.MaxPasswordLength)
            .WithMessage("Длина пароля должна быть от 10 до 128 символов.");
    }

    public string? GetValidationError(Registration input)
    {
        FluentValidation.Results.ValidationResult validation = Validate(input);
        return validation.IsValid ? null : string.Join(" ", validation.Errors.Select(error => error.ErrorMessage));
    }
}