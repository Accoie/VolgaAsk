namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

internal sealed class DocumentLink
{
    public Guid DocumentId { get; set; }

    public Guid TargetDocumentId { get; set; }
}