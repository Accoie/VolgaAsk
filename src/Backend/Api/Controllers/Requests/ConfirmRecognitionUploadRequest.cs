using System.ComponentModel.DataAnnotations;

using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Domain.Entities;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record ConfirmRecognitionUploadRequest(
    IFormFile File,
    [MaxLength(UploadLimits.MaxRecognitionFieldsBytes)] string Fields,
    [MaxLength(ExtractRecognitionFieldsRequest.MaxTranscriptLengthCharacters)] string? Transcript)
{
    internal string FileName => DocumentUploadRules.GetFileName(File.FileName);

    internal string? ValidateSource()
    {
        if (File.Length is <= 0 or > DocumentUploadRules.MaxRecognitionBytes)
        {
            return UploadErrors.InvalidRecognitionFile;
        }

        if (!DocumentUploadRules.IsValidFileName(FileName))
        {
            return UploadErrors.InvalidFileName;
        }

        if (Transcript?.Contains('\0') == true)
        {
            return UploadErrors.InvalidTranscript;
        }

        return null;
    }

    internal async Task<OriginalFile> ReadOriginalFileAsync(
        Guid id,
        string mediaType,
        CancellationToken cancellationToken)
    {
        byte[] content = new byte[File.Length];
        await using Stream stream = File.OpenReadStream();
        await stream.ReadExactlyAsync(content, cancellationToken);
        return new OriginalFile
        {
            Id = id,
            Filename = FileName,
            ContentType = mediaType,
            Content = content,
            Transcript = Transcript ?? "",
        };
    }
}