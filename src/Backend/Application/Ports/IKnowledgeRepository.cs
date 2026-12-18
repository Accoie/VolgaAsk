namespace VolgaAsk;

public interface IKnowledgeRepository
{
    Task<int> DeleteAsync(Guid id, CancellationToken cancellationToken);

    Task<bool> RegisterAsync(PdfRegistration pdf, CancellationToken cancellationToken);

    Task CleanupFailedRegistrationAsync(Guid id);
}