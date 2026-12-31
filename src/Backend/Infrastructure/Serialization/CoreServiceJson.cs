using System.Text.Json;
using System.Text.Json.Serialization;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Infrastructure.Serialization;

public static class CoreServiceJson
{
    public static readonly JsonSerializerOptions Options = new(JsonSerializerDefaults.Web)
    {
        Converters =
        {
            new DocumentSessionConverter(),
            new FieldValueConverter(),
            new JsonStringEnumConverter<IntentAction>(JsonNamingPolicy.SnakeCaseLower, allowIntegerValues: false),
            new JsonStringEnumConverter<QuestionKind>(JsonNamingPolicy.SnakeCaseLower, allowIntegerValues: false),
            new JsonStringEnumConverter<DialogState>(JsonNamingPolicy.SnakeCaseUpper, allowIntegerValues: false),
            new JsonStringEnumConverter(JsonNamingPolicy.CamelCase, allowIntegerValues: false),
        },
    };
}