using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Templates;
using VolgaAsk.Application.Ports.Templates;

namespace VolgaAsk.Application.UseCases.Templates;

public sealed class RegisterTemplateUseCase(ITemplateEditor editor)
{
    public async Task<TemplateResponse?> ExecuteAsync(TemplateUpload upload, CancellationToken cancellationToken)
    {
        string filename = DocumentUploadRules.GetFileName(upload.Filename);
        if (string.IsNullOrWhiteSpace(upload.Title) || upload.Title.Length > DocumentUploadRules.MaxTitleLength)
        {
            return null;
        }

        if (upload.Length is <= 0 or > DocumentUploadRules.MaxTemplateBytes)
        {
            return null;
        }

        if (!DocumentUploadRules.IsValidFileName(filename) || !IsSupported(filename))
        {
            return null;
        }

        TemplateUpload normalized = upload with { Filename = filename, Title = upload.Title.Trim() };
        return await editor.UploadTemplateAsync(normalized, cancellationToken);
    }

    private static bool IsSupported(string filename)
    {
        return DocumentUploadRules.IsPdf(filename) || filename.EndsWith(DocumentUploadRules.DocxExtension, StringComparison.OrdinalIgnoreCase);
    }
}