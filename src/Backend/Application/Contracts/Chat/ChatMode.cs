namespace VolgaAsk.Application.Contracts.Chat;

public enum ChatMode
{
    /// <summary>Определить намерение по сообщению.</summary>
    Auto,

    /// <summary>Начать оформление документа.</summary>
    Document,

    /// <summary>Задать вопрос по университету.</summary>
    Question,

    /// <summary>Исправить ранее созданный документ.</summary>
    Revise,

    /// <summary>Применить выбранный вариант.</summary>
    Select,

    /// <summary>Подтвердить введённые данные.</summary>
    Confirm,
}