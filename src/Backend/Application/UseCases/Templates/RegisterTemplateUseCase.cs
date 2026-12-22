using VolgaAsk.Application.Contracts.Templates;
using VolgaAsk.Application.Ports.Templates;

namespace VolgaAsk.Application.UseCases.Templates;

public sealed class RegisterTemplateUseCase(ITemplateEditor editor)
{
    public const int MaxFileSizeBytes = 12 * 1024 * 1024;
    private const int MaxFileNameLengthCharacters = 255;

    public async Task<TemplateResponse?> ExecuteAsync(TemplateUpload upload, CancellationToken cancellationToken)
    {
        string filename = Path.GetFileName(upload.Filename.Replace('\\', '/'));
        if (string.IsNullOrWhiteSpace(upload.Title) || filename.Length > MaxFileNameLengthCharacters)
        {
            return null;
        }

        if (upload.Length is <= 0 or > MaxFileSizeBytes || !IsSupported(filename))
        {
            return null;
        }

        return await editor.UploadTemplateAsync(upload.Content, filename, upload.Title.Trim(), cancellationToken);
    }

    private static bool IsSupported(string filename)
    {
        string extension = Path.GetExtension(filename);
        return extension.Equals(".docx", StringComparison.OrdinalIgnoreCase) ||
            extension.Equals(".pdf", StringComparison.OrdinalIgnoreCase);
    }
}