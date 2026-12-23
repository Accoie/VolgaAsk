using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Recognition;

namespace VolgaAsk.Api.Controllers.Requests;

internal static class UploadErrors
{
    public const string MissingCatalogDocument = "Укажите документ из каталога.";
    public const string MissingDocumentDetails = "Укажите официальное название и дату документа.";
    public const string InvalidFileName = "Укажите корректное имя файла.";
    public const string InvalidTranscript = "В распознанном тексте есть недопустимый символ.";

    public static readonly string InvalidTemplate = WithSizeLimit(
        "Укажите название и выберите DOCX или PDF", DocumentUploadRules.MaxTemplateBytes);

    public static readonly string InvalidKnowledgePdf = WithSizeLimit(
        "Выберите PDF размером", DocumentUploadRules.MaxKnowledgePdfBytes);

    public static readonly string InvalidRecognitionFile = WithSizeLimit(
        $"Выберите файл одного из форматов ({string.Join(", ", RecognitionMediaTypes.FormatNames)})", DocumentUploadRules.MaxRecognitionBytes);

    private static string WithSizeLimit(string message, int bytes)
    {
        decimal megabytes = (decimal)bytes / DocumentUploadRules.BytesPerMegabyte;
        return $"{message} до {megabytes} МБ.";
    }
}