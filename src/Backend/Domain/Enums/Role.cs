namespace VolgaAsk.Domain.Enums;

public enum Role : short
{
    /// <summary>Студент.</summary>
    Student = 1,

    /// <summary>Сотрудник с доступом к обработке заявлений.</summary>
    Employee = 2,

    /// <summary>Сотрудник с правом управления аккаунтами.</summary>
    Admin = 3,
}