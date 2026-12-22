namespace VolgaAsk.Domain.Entities;

public sealed class OriginalFile
{
    public Guid Id { get; init; }

    public required string Filename { get; init; }

    public required string ContentType { get; init; }

    public required byte[] Content { get; init; }

    public required string Transcript { get; init; }
}