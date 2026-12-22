using System.Text.Json;
using System.Text.Json.Serialization;

using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Infrastructure.Serialization;

/// <summary>Сохраняет неизвестные поля генератора при чтении и повторной отправке формы.</summary>
public sealed class DocumentSessionConverter : JsonConverter<DocumentSession>
{
    public override DocumentSession Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options)
    {
        Payload payload = JsonSerializer.Deserialize<Payload>(ref reader, options) ?? throw new JsonException();
        return new DocumentSession
        {
            State = payload.State,
            TemplateId = payload.TemplateId,
            Message = payload.Message ?? "",
            Options = payload.Options ?? [],
            Candidates = payload.Candidates ?? [],
            Form = JsonSerializer.Serialize(payload.Form),
        };
    }

    public override void Write(Utf8JsonWriter writer, DocumentSession value, JsonSerializerOptions options)
    {
        Payload payload = new(value.State, value.TemplateId, value.Message, value.Options, value.Candidates)
        {
            Form = value.Form == null ? [] : JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(value.Form) ?? [],
        };
        JsonSerializer.Serialize(writer, payload, options);
    }

    private sealed record Payload(
        [property: JsonConverter(typeof(DialogStateConverter))] DialogState State,
        [property: JsonPropertyName("template_id")] string? TemplateId,
        string? Message,
        string[]? Options,
        TemplateCandidate[]? Candidates)
    {
        [JsonExtensionData]
        public Dictionary<string, JsonElement> Form { get; init; } = [];
    }
}