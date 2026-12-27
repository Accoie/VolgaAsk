using System.ComponentModel.DataAnnotations;
using System.Text.Json.Serialization;

namespace VolgaAsk.Application.Contracts.Templates;

public sealed record TemplateComponent(
    [Required, MaxLength(TemplateLimits.MaxLabelLength)] string Label,
    bool Required = true,
    [MaxLength(TemplateLimits.MaxDescriptionLength)] string? Description = null,
    FieldType? Type = null,
    string[]? Options = null,
    ComponentBounds? Constraints = null,
    [property: JsonPropertyName("profile_key"), JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    [MaxLength(TemplateLimits.MaxProfileKeyLength)] string? ProfileKey = null);