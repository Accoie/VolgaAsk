namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

internal sealed class CatalogMatch
{
    public required CatalogDocument Entry { get; init; }

    public bool OtherCopy { get; init; }

    public bool InLibrary { get; init; }
}