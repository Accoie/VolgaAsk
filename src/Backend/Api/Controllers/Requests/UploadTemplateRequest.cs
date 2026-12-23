using System.ComponentModel.DataAnnotations;

using VolgaAsk.Application.Contracts;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record UploadTemplateRequest(
    IFormFile File,
    [MaxLength(DocumentUploadRules.MaxTitleLength)] string Title);