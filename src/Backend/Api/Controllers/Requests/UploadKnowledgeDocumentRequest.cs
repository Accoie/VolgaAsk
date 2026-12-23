using System.ComponentModel.DataAnnotations;

using VolgaAsk.Application.Contracts;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record UploadKnowledgeDocumentRequest(
    IFormFile File,
    [MaxLength(DocumentUploadRules.MaxTitleLength)] string Title,
    DateOnly Date,
    DateOnly? EffectiveDate,
    Guid[]? TargetIds);