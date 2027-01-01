using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Application.Contracts.Chat;

public sealed class AssistantMessageOptions
{
    public const string SectionName = "Assistant:Messages";

    [Required]
    public required string TemplateSelection { get; init; }

    [Required]
    public required string Cancellation { get; init; }

    [Required]
    public required string CancellationPrompt { get; init; }

    [Required]
    public required string NamedCancellationPrompt { get; init; }

    [Required]
    public required string Clarification { get; init; }
}