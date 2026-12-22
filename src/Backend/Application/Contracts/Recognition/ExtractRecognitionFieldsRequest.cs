using System.ComponentModel.DataAnnotations;
using System.Text.Json.Serialization;

namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record ExtractRecognitionFieldsRequest(
    [property: JsonPropertyName("template_id")][Required] string TemplateId,
    [Range(1, int.MaxValue)] int Revision,
    [MaxLength(ExtractRecognitionFieldsRequest.MaxTranscriptLengthCharacters)] string? Text)
{
    public const int MaxTranscriptLengthCharacters = 60000;
}