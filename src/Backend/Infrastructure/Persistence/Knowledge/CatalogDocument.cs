namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

internal sealed class CatalogDocument
{
    public Guid Id { get; set; }

    public string Url { get; set; } = "";

    public string Title { get; set; } = "";

    public string Filename { get; set; } = "";

    public string? Checksum { get; set; }

    public bool Available { get; set; }
}