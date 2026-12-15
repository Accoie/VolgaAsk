using System.ComponentModel.DataAnnotations.Schema;

namespace VolgaAsk;

public sealed class RecognizedDocument
{
    public Guid Id { get; init; }
    public required string TemplateId { get; init; }
    public int Revision { get; init; }
    [Column(TypeName = "jsonb")]
    public required string Values { get; init; }
    public string? SourcePath { get; init; }
    public ApplicationSource? Source { get; init; }
    public Guid CreatedBy { get; init; }
    public DateTimeOffset CreatedAt { get; init; } = DateTimeOffset.UtcNow;
}

public sealed class ApplicationSource
{
    public Guid Id { get; init; }
    public required string Filename { get; init; }
    public required string ContentType { get; init; }
    public required byte[] Content { get; init; }
    public required string Transcript { get; init; }
}
