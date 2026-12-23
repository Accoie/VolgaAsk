namespace VolgaAsk.Domain.Rules;

/// <summary>Проверка логина и извлечение студенческого номера.</summary>
public static partial class StudentLogin
{
    public const string Error = "Логин студента — латинская s и номер студента, включая начальные нули.";

    private const string LoginPattern = @"^s[0-9]{2,50}\z";

    public static bool IsValid(string? login)
    {
        return login != null && GetLoginPattern().IsMatch(login);
    }

    public static string GetStudentNumber(string login)
    {
        return IsValid(login) ? login[1..] : throw new ArgumentException(Error);
    }

    [System.Text.RegularExpressions.GeneratedRegex(LoginPattern)]
    private static partial System.Text.RegularExpressions.Regex GetLoginPattern();
}