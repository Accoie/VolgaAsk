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
    public Guid CreatedBy { get; init; }
    public DateTimeOffset CreatedAt { get; init; } = DateTimeOffset.UtcNow;
}
