namespace VolgaAsk.Domain.Enums;

public enum AccountAccessChangeResult
{
    /// <summary>Изменения сохранены.</summary>
    Applied,

    /// <summary>Аккаунт отсутствует.</summary>
    Missing,

    /// <summary>Попытка заблокировать собственную запись.</summary>
    SelfBlock,

    /// <summary>Попытка снять собственные административные права.</summary>
    SelfDemotion,

    /// <summary>Нет корректного студенческого номера.</summary>
    InvalidStudentLogin,

    /// <summary>У инициатора отозваны права.</summary>
    Revoked,

    /// <summary>Должен остаться действующий администратор.</summary>
    LastAdministrator,
}