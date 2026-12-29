using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Infrastructure.Options;

public sealed class StorageOptions
{
    public const string SectionName = "Storage";

    [Required]
    public required string DocumentsRoot { get; init; }

    [Required]
    public required string KnowledgeRoot { get; init; }
}