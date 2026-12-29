using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Api.Options;

internal sealed class DatabaseOptions
{
    public const string SectionName = "Databases";

    [Required]
    public string? App { get; set; }

    [Required]
    public string? Knowledge { get; set; }

    public string? AppPassword { get; init; }

    public string? KnowledgePassword { get; init; }
}