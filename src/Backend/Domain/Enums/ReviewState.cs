namespace VolgaAsk.Domain.Enums;

/// <summary>Состояние проверки созданного документа.</summary>
public enum ReviewState
{
    /// <summary>Пользователь ещё не запрашивал проверку.</summary>
    NotRequested,

    /// <summary>Проверка ожидает запуска или уже выполняется.</summary>
    Pending,

    /// <summary>Проверка завершена, отчёт доступен пользователю.</summary>
    Completed,

    /// <summary>Проверка завершилась ошибкой. Её можно запросить повторно.</summary>
    Failed,
}