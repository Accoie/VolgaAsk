using VolgaAsk.Domain.Entities;

namespace VolgaAsk.Infrastructure.Persistence.Recognition;

public sealed class RecognizedDocument
{
    public Guid Id { get; init; }

    public required string TemplateId { get; init; }

    public int Revision { get; init; }

    public required string Values { get; init; }

    public string? SourcePath { get; init; }

    public OriginalFile? Source { get; init; }

    public Guid CreatedBy { get; init; }

    public DateTimeOffset CreatedAt { get; init; } = DateTimeOffset.UtcNow;
}