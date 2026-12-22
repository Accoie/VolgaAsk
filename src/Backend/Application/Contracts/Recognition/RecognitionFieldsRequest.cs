using System.ComponentModel.DataAnnotations;
using System.Text.Json.Serialization;

using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognitionFieldsRequest(
    [property: JsonPropertyName("template_id")][Required] string TemplateId,
    [Range(1, int.MaxValue)] int Revision,
    [Required] Dictionary<string, FieldValue> Values);