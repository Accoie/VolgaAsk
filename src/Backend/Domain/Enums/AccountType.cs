namespace VolgaAsk.Domain.Enums;

public enum AccountType : short
{
    /// <summary>Учётная запись с профилем студента.</summary>
    Student = 1,

    /// <summary>Профиль сотрудника, в том числе администратора.</summary>
    Employee = 2,
}