using System.ComponentModel.DataAnnotations;

using System.Text.Json.Serialization;

namespace VolgaAsk;

public sealed record ExtractionInput(
    [property: JsonPropertyName("template_id")][Required] string TemplateId,
    [Range(1, int.MaxValue)] int Revision,
    [MaxLength(RecognitionController.TranscriptLimit)] string? Text);