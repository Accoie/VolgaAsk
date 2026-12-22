namespace VolgaAsk.Application.Ports.Templates;

public interface IPublishedTemplateReader
{
    Task<List<string>> GetTemplateTitlesAsync(int limit, CancellationToken cancellationToken);
}