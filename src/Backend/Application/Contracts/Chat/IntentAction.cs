namespace VolgaAsk.Application.Contracts.Chat;

public enum IntentAction
{
    /// <summary>Поддержать обычный разговор.</summary>
    Chat,

    /// <summary>Найти ответ по документам университета.</summary>
    KnowledgeQuestion,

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