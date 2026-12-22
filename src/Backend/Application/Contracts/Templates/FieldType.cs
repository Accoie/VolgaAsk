namespace VolgaAsk.Application.Contracts.Templates;

public enum FieldType
{
    /// <summary>Произвольный текст.</summary>
    String,

    /// <summary>Календарная дата.</summary>
    Date,

    /// <summary>Целое число.</summary>
    Integer,

    /// <summary>Один из вариантов компонента.</summary>
    Choice,
}