using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Infrastructure.Options;

public sealed class AdminOptions
{
    public const string SectionName = "Admin";

    [Required]
    public required string Login { get; init; }

    [Required]
    public required string Name { get; init; }

    [Required]
    public required string Password { get; init; }
}