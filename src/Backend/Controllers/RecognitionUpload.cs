using System.ComponentModel.DataAnnotations;

namespace VolgaAsk;

public sealed record RecognitionUpload(
    IFormFile File,
    [MaxLength(RecognitionController.FieldsLimit)] string Fields,
    [MaxLength(ExtractionInput.TranscriptLimit)] string? Transcript);