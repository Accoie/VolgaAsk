namespace VolgaAsk.Domain.Enums;

public enum QuestionKind
{
    /// <summary>Самостоятельный вопрос.</summary>
    NewQuestion = 0,

    /// <summary>Уточнение предыдущего вопроса.</summary>
    FollowUp = 1,

    /// <summary>Запрос источников ответа.</summary>
    SourceRequest = 2,

    /// <summary>Просьба пояснить ответ.</summary>
    Explanation = 3,

    /// <summary>Просьба перепроверить ответ.</summary>
    Verification = 4,

    /// <summary>Неформальное общение.</summary>
    SmallTalk = 5,

    /// <summary>Запрос вне тематики университета.</summary>
    OutOfScope = 6,

    /// <summary>Открытие каталога бланков в чате.</summary>
    TemplateCatalog = 7,
}