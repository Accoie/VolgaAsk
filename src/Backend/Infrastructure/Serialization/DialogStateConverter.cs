using System.Text.Json;
using System.Text.Json.Serialization;

using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Infrastructure.Serialization;

/// <summary>Читает прежнее обозначение сводки в сохранённых сессиях генератора.</summary>
public sealed class DialogStateConverter : JsonConverter<DialogState>
{
    public override DialogState Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        if (reader.TokenType == JsonTokenType.String)
        {
            switch (reader.GetString())
            {
                case "":
                    return DialogState.AwaitingDocument;
                case "REVIEW":
                    return DialogState.AwaitingGenerationConfirmation;
            }
        }

        return JsonSerializer.Deserialize<DialogState>(ref reader, options);
    }

    public override void Write(Utf8JsonWriter writer, DialogState value, JsonSerializerOptions options)
    {
        JsonSerializer.Serialize(writer, value, options);
    }
}