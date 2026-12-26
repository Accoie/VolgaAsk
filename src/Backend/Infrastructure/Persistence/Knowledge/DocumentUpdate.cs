namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

internal sealed class DocumentUpdate
{
    public Guid DocumentId { get; init; }

    public Guid PreviousId { get; init; }
}