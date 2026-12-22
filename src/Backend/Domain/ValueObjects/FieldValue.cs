namespace VolgaAsk.Domain.ValueObjects;

/// <summary>Значение поля формы. Пустое поле отличается от нуля и пустой строки.</summary>
public readonly record struct FieldValue
{
    public FieldValue(string text)
    {
        Text = text;
    }

    public FieldValue(long number)
    {
        Number = number;
    }

    public string? Text { get; }

    public long? Number { get; }
}