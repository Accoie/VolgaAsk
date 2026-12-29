using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Infrastructure.Options;

public sealed class UniversityOptions
{
    public const string SectionName = "University";

    [Required]
    public required string ActiveStatus { get; init; }

    [Required]
    public required string ApplicantNameSource { get; init; }

    public Dictionary<string, Dictionary<string, string>> ProfileChoices { get; init; } = new(StringComparer.OrdinalIgnoreCase);
}