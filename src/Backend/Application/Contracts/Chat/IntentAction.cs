namespace VolgaAsk.Application.Contracts.Chat;

public enum IntentAction
{
    /// <summary>Ответить на вопрос.</summary>
    Question,

    /// <summary>Оформить документ.</summary>
    Document,

    /// <summary>Уточнить намерение пользователя.</summary>
    Clarify,

    /// <summary>Продолжить текущий диалог.</summary>
    Continue,

    /// <summary>Отменить оформление.</summary>
    Cancel,

    /// <summary>Приостановить оформление.</summary>
    Pause,

    /// <summary>Вернуться к черновику.</summary>
    Resume,

    /// <summary>Исправить документ.</summary>
    Revise,
}