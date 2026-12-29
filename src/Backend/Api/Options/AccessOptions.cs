using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Api.Options;

internal sealed class AccessOptions
{
    public const string SectionName = "Access";

    [Required]
    public required string KeysDirectory { get; init; }

    public bool LoginLimitAtProxy { get; init; }
}