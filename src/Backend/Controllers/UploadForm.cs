using System.ComponentModel.DataAnnotations;

namespace VolgaAsk;

public sealed record UploadForm(
    IFormFile File,
    [MaxLength(500)] string Title,
    DateOnly Date,
    DateOnly? EffectiveDate,
    Guid[]? TargetIds);