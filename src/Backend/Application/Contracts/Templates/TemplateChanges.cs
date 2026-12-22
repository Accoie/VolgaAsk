using System.ComponentModel.DataAnnotations;
using System.Text.Json.Serialization;

namespace VolgaAsk.Application.Contracts.Templates;

public sealed record TemplateChanges(
    [Required, MaxLength(500)] string Title,
    int Revision,
    [Required, MaxLength(2000)] List<ParagraphEdit> Edits,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] List<TemplateFieldSettings>? Fields = null);