namespace VolgaAsk.Api.Controllers.Requests;

internal static class UploadLimits
{
    public const int MultipartOverheadBytes = 64 * 1024;
    public const int MaxRecognitionFieldsBytes = 512 * 1024;
    public const int RecognitionMetadataBytes = 1024 * 1024;
}