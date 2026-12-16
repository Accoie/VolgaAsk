using System.ComponentModel.DataAnnotations;
using System.Security.Claims;
using FluentValidation;

namespace VolgaAsk;

public record Credentials(string Login, string Password);
public record Registration(string Login, string Name, string Password, Role Role);
public record CreateAccount(string Login, string Name, string Password, [Required] Role? Role);
public record ChangeRole([Required] Role? Role);
public record ChangeAccess([Required] bool? IsActive);
public enum ChatMode { Auto, Document, Question, Revise, Select, Confirm }
public enum ChatChoice { Document, Question }
public record Ask([Required, MaxLength(4000)] string Question,
    ChatMode Mode = ChatMode.Auto,
    Guid? ReviseFile = null,
    ChatChoice? Choice = null);
public record ChatTurn(long Id, Guid ChatId, string Question, string Answer, Guid? FileId,
    string? DocumentTitle, string? Report, bool AwaitingConfirmation, bool AwaitingIntent, string[] Options,
    ChatSource[] Sources);
public record ChatSource(string Title, int[] Pages, Guid? DocumentId,
    [property: System.Text.Json.Serialization.JsonIgnore] string? Version);
public record AccountInfo(Guid Id, string Login, string Name, Role Role, bool IsActive, string Initials);
public record ChatInfo(Guid Id, string Title, DateTime UpdatedAt);
internal record AnswerSource(string DocumentId, int ChunkId, int[] Pages, string Title, string? Version);
internal record RagEvent(string Type, string Text = "", AnswerSource[]? Sources = null);

public sealed class CredentialRules : AbstractValidator<Registration>
{
    private const string InvalidLogin = "Логин должен содержать от 3 до 64 латинских букв, цифр или символов . _ -";
    private const string InvalidName = "Введите имя длиной до 80 символов.";
    private const string InvalidPassword = "Длина пароля должна быть от 10 до 128 символов.";

    public CredentialRules()
    {
        RuleFor(x => x.Login).NotEmpty().Matches("^[a-zA-Z0-9_.-]{3,64}\\z")
            .WithMessage(InvalidLogin);
        RuleFor(x => x.Login).Must(StudentLogin.Valid)
            .When(x => x.Role == Role.Student)
            .WithMessage(StudentLogin.Error);
        RuleFor(x => x.Name).NotEmpty().MaximumLength(80)
            .WithMessage(InvalidName);
        RuleFor(x => x.Password).NotEmpty().Length(10, 128)
            .WithMessage(InvalidPassword);
    }
}

public static class Claims
{
    public static Guid AccountId(this ClaimsPrincipal user) =>
        Guid.Parse(user.FindFirstValue(ClaimTypes.NameIdentifier)!);
}

internal static partial class StudentLogin
{
    internal const string Error = "Логин студента — латинская s и номер студента, например s000123250.";

    [System.Text.RegularExpressions.GeneratedRegex(@"^s[0-9]{2,50}\z")]
    private static partial System.Text.RegularExpressions.Regex Pattern();
    internal static bool Valid(string? login) => login != null && Pattern().IsMatch(login);
    internal static string Number(string login) => Valid(login) ? login[1..] : throw new ArgumentException(Error);
}
