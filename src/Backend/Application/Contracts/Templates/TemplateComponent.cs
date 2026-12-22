using System.ComponentModel.DataAnnotations;
using System.Text.Json.Serialization;

namespace VolgaAsk.Application.Contracts.Templates;

public sealed record TemplateComponent(
    [Required, MaxLength(160)] string Label,
    bool Required = true,
    [MaxLength(500)] string? Question = null,
    FieldType? Type = null,
    string[]? Options = null,
    ComponentBounds? Constraints = null,
    [property: JsonPropertyName("profile_key"), JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    [MaxLength(100)] string? ProfileKey = null);