namespace VolgaAsk.Domain.Enums;

public enum DialogState
{
    /// <summary>Ожидается выбор шаблона.</summary>
    AwaitingDocument,

    /// <summary>Заполняются поля документа.</summary>
    CollectingData,

    /// <summary>Пользователь проверяет данные перед генерацией.</summary>
    AwaitingGenerationConfirmation,

    /// <summary>Файл создан.</summary>
    Generated,

    /// <summary>Оформление отменено.</summary>
    Cancelled,
}