using System.Text.Json;
using System.Text.Json.Serialization;

using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Infrastructure.Serialization;

public sealed class FieldValueConverter : JsonConverter<FieldValue>
{
    public override FieldValue Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        return reader.TokenType switch
        {
            JsonTokenType.Null => default,
            JsonTokenType.String => new FieldValue(reader.GetString()!),
            JsonTokenType.Number when reader.TryGetInt64(out long number) => new FieldValue(number),
            _ => throw new JsonException("Значение поля должно быть строкой, целым числом или null."),
        };
    }

    public override void Write(Utf8JsonWriter writer, FieldValue value, JsonSerializerOptions options)
    {
        if (value.Number is long number)
        {
            writer.WriteNumberValue(number);
            return;
        }

        writer.WriteStringValue(value.Text);
    }
}