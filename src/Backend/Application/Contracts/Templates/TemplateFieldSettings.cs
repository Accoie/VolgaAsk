using System.ComponentModel.DataAnnotations;
using System.Text.Json.Serialization;

namespace VolgaAsk.Application.Contracts.Templates;

public sealed record TemplateFieldSettings(
    string Key,
    string Label,
    bool Required,
    string? Question,
    FieldType? Type = null,
    string[]? Options = null,
    ComponentBounds? Constraints = null,
    [property: JsonPropertyName("profile_key"), JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    [MaxLength(TemplateLimits.MaxProfileKeyLength)] string? ProfileKey = null);