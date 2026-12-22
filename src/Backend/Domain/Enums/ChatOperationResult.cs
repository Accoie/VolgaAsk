namespace VolgaAsk.Domain.Enums;

public enum ChatOperationResult
{
    /// <summary>Операция выполнена.</summary>
    Completed,

    /// <summary>Чат или файл недоступен пользователю.</summary>
    Missing,

    /// <summary>В чате уже обрабатывается запрос.</summary>
    Busy,

    /// <summary>Ответ относится к предыдущему шагу диалога.</summary>
    StaleChoice,

    /// <summary>Для редактирования нужен файл.</summary>
    RevisionRequired,
}