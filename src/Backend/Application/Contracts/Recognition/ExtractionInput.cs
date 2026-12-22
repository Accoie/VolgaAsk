using System.ComponentModel.DataAnnotations;

using System.Text.Json.Serialization;

namespace VolgaAsk;

public sealed record ExtractionInput(
    [property: JsonPropertyName("template_id")][Required] string TemplateId,
    [Range(1, int.MaxValue)] int Revision,
    [MaxLength(ExtractionInput.TranscriptLimit)] string? Text)
{
    public const int TranscriptLimit = 60000;
}