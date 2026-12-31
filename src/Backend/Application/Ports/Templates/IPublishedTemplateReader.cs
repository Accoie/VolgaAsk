using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Application.Ports.Templates;

public interface IPublishedTemplateReader
{
    Task<TemplateCandidate[]> ListPublishedAsync(CancellationToken cancellationToken);

    Task<List<string>> GetTemplateTitlesAsync(int limit, CancellationToken cancellationToken);
}