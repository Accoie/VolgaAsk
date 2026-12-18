namespace VolgaAsk;

public interface IFieldCatalog
{
    Task<List<ArchivedField>> GetFieldsAsync(TemplateVersion[] versions, CancellationToken cancellationToken);
}