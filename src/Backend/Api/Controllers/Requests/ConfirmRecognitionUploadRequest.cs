using System.ComponentModel.DataAnnotations;

using VolgaAsk.Application.Contracts.Recognition;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record ConfirmRecognitionUploadRequest(
    IFormFile File,
    [MaxLength(RecognitionController.MaxFieldsSizeBytes)] string Fields,
    [MaxLength(ExtractRecognitionFieldsRequest.MaxTranscriptLengthCharacters)] string? Transcript);