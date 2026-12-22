using VolgaAsk.Application.Contracts.Templates;

namespace VolgaAsk.Application.Ports.Templates;

public interface ITemplateEditor
{
    Task<TemplateResponse> GetTemplateLibraryAsync(CancellationToken cancellationToken);

    Task<TemplateResponse> GetTemplateCatalogAsync(CancellationToken cancellationToken);

    Task<TemplateResponse> UploadTemplateAsync(Stream stream, string filename, string title, CancellationToken cancellationToken);

    Task<TemplateResponse> DeleteTemplateAsync(string id, CancellationToken cancellationToken);

    Task<TemplateResponse> ImportTemplateAsync(string source, CancellationToken cancellationToken);

    Task<TemplateResponse> CreateComponentAsync(TemplateComponent component, CancellationToken cancellationToken);

    Task<TemplateResponse> UpdateComponentAsync(string key, TemplateComponent component, CancellationToken cancellationToken);

    Task<TemplateResponse> DeleteComponentAsync(string key, CancellationToken cancellationToken);

    Task<TemplateResponse> GetTemplateEditorAsync(string id, CancellationToken cancellationToken);

    Task<TemplateResponse> GetTemplateSourceAsync(string id, CancellationToken cancellationToken);

    Task<TemplateResponse> PreviewTemplateAsync(string id, TemplateChanges changes, CancellationToken cancellationToken);

    Task<TemplateResponse> GetTemplateLayoutAsync(string id, TemplateChanges changes, CancellationToken cancellationToken);

    Task<TemplateResponse> PublishTemplateAsync(string id, TemplateChanges changes, CancellationToken cancellationToken);
}