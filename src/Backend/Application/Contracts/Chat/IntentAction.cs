namespace VolgaAsk.Application.Contracts.Chat;

public enum IntentAction
{
    /// <summary>Ответить на вопрос.</summary>
    Question,

    /// <summary>Рассказать о VolgaAsk и доступных функциях.</summary>
    Capabilities,

    /// <summary>Показать опубликованные шаблоны для оформления.</summary>
    ListTemplates,

    /// <summary>Оформить документ.</summary>
    Document,

    /// <summary>Уточнить намерение пользователя.</summary>
    Clarify,

    /// <summary>Продолжить заполнение документа.</summary>
    ContinueDocument,

    /// <summary>Отменить оформление.</summary>
    Cancel,
}