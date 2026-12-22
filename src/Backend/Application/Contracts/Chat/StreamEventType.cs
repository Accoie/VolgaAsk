namespace VolgaAsk.Application.Contracts.Chat;

public enum StreamEventType
{
    /// <summary>Тип события не указан.</summary>
    Unknown,

    /// <summary>Фрагмент ответа.</summary>
    Token,

    /// <summary>Завершение ответа.</summary>
    Done,

    /// <summary>Ошибка при обработке запроса.</summary>
    Error,
}