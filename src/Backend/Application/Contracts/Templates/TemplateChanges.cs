using System.ComponentModel.DataAnnotations;
using System.Text.Json.Serialization;

namespace VolgaAsk.Application.Contracts.Templates;

public sealed record TemplateChanges(
    [Required, MaxLength(DocumentUploadRules.MaxTitleLength)] string Title,
    int Revision,
    [Required, MaxLength(TemplateLimits.MaxParagraphEdits)] List<ParagraphEdit> Edits,
    [property: JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)] List<TemplateFieldSettings>? Fields = null);