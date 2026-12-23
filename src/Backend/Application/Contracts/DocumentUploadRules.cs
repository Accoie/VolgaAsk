namespace VolgaAsk.Application.Contracts;

public static class DocumentUploadRules
{
    public const int BytesPerMegabyte = 1024 * 1024;
    public const int MaxTitleLength = 500;
    public const int MaxFileNameLength = 255;
    public const int MaxTemplateBytes = DefaultFileSizeBytes;
    public const int MaxRecognitionBytes = DefaultFileSizeBytes;
    public const int MaxKnowledgePdfBytes = 48 * BytesPerMegabyte;
    public const string PdfExtension = ".pdf";
    public const string DocxExtension = ".docx";

    private const int DefaultFileSizeBytes = 12 * BytesPerMegabyte;

    public static string GetFileName(string path)
    {
        return Path.GetFileName(path.Replace('\\', '/'));
    }

    public static bool IsValidFileName(string filename)
    {
        if (string.IsNullOrWhiteSpace(filename) || filename.Length > MaxFileNameLength)
        {
            return false;
        }

        return !filename.Any(char.IsControl);
    }

    public static bool IsValidKnowledgePdf(string filename, long length)
    {
        if (length is <= 0 or > MaxKnowledgePdfBytes)
        {
            return false;
        }

        return IsPdf(filename);
    }

    public static bool IsPdf(string filename)
    {
        return filename.EndsWith(PdfExtension, StringComparison.OrdinalIgnoreCase);
    }
}