namespace VolgaAsk.Application.Ports.Knowledge;

public interface IKnowledgeDocumentTitleRepository
{
    Task<List<string>> GetDocumentTitlesAsync(int limit, CancellationToken cancellationToken);
}