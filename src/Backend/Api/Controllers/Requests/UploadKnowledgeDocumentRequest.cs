using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record UploadKnowledgeDocumentRequest(
    IFormFile File,
    [MaxLength(500)] string Title,
    DateOnly Date,
    DateOnly? EffectiveDate,
    Guid[]? TargetIds);