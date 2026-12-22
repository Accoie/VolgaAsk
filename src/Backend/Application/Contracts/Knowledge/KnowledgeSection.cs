namespace VolgaAsk.Application.Contracts.Knowledge;

public enum KnowledgeSection
{
    /// <summary>Документы в базе знаний.</summary>
    Library,

    /// <summary>Доступные для добавления документы портала.</summary>
    Portal,

    /// <summary>База знаний и доступные документы портала.</summary>
    All,
}