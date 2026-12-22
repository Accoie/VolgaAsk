namespace VolgaAsk;

public interface ITemplateEditor
{
    Task<TemplateResponse> GetLibraryAsync(CancellationToken cancellationToken);

    Task<TemplateResponse> GetCatalogAsync(CancellationToken cancellationToken);

    Task<TemplateResponse> UploadAsync(Stream stream, string filename, string title, CancellationToken cancellationToken);

    Task<TemplateResponse> DeleteAsync(string id, CancellationToken cancellationToken);

    Task<TemplateResponse> ImportAsync(string source, CancellationToken cancellationToken);

    Task<TemplateResponse> CreateComponentAsync(TemplateComponent component, CancellationToken cancellationToken);

    Task<TemplateResponse> UpdateComponentAsync(string key, TemplateComponent component, CancellationToken cancellationToken);

    Task<TemplateResponse> DeleteComponentAsync(string key, CancellationToken cancellationToken);

    Task<TemplateResponse> GetEditorAsync(string id, CancellationToken cancellationToken);

    Task<TemplateResponse> GetSourceAsync(string id, CancellationToken cancellationToken);

    Task<TemplateResponse> PreviewAsync(string id, TemplateChanges changes, CancellationToken cancellationToken);

    Task<TemplateResponse> GetLayoutAsync(string id, TemplateChanges changes, CancellationToken cancellationToken);

    Task<TemplateResponse> PublishAsync(string id, TemplateChanges changes, CancellationToken cancellationToken);
}