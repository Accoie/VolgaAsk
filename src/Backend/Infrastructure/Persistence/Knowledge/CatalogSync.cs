namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

internal sealed class CatalogSync
{
    public bool Id { get; set; }

    public DateTime? Refreshed { get; set; }

    public string? Error { get; set; }
}