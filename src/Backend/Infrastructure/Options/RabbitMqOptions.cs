using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Infrastructure.Options;

public sealed class RabbitMqOptions
{
    public const string SectionName = "RabbitMQ";

    [Required]
    public required string Host { get; init; }

    [Range(1, 65535)]
    public required int Port { get; init; }

    [Required]
    public required string User { get; init; }

    [Required]
    public required string Password { get; init; }
}