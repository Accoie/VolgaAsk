using VolgaAsk.Application.Contracts.Recognition;

namespace VolgaAsk.Application.Ports.Templates;

public interface ITemplateFieldCatalog
{
    Task<List<ArchivedTemplateField>> GetArchivedTemplateFieldsAsync(TemplateVersion[] versions, CancellationToken cancellationToken);
}