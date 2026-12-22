namespace VolgaAsk.Application.Contracts.Chat;

public enum DocumentMode
{
    /// <summary>Начать оформление.</summary>
    Start,

    /// <summary>Обработать очередной ответ.</summary>
    Continue,

    /// <summary>Вернуться к редактированию.</summary>
    Revise,

    /// <summary>Передать выбранный вариант.</summary>
    Select,

    /// <summary>Подтвердить данные для генерации.</summary>
    Confirm,
}