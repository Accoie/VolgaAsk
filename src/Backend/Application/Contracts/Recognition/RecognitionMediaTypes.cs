using System.Net.Http.Headers;
using System.Net.Mime;

namespace VolgaAsk.Application.Contracts.Recognition;

public static class RecognitionMediaTypes
{
    private static readonly Dictionary<string, string> s_formats = new(StringComparer.OrdinalIgnoreCase)
    {
        [MediaTypeNames.Image.Jpeg] = "JPEG",
        [MediaTypeNames.Image.Png] = "PNG",
        [DocumentMediaTypes.Docx] = "DOCX",
        [MediaTypeNames.Application.Pdf] = "PDF",
        [MediaTypeNames.Text.Plain] = "TXT",
    };

    public static IEnumerable<string> Supported => s_formats.Keys;

    public static IEnumerable<string> FormatNames => s_formats.Values;

    public static string? GetSupportedType(string? contentType)
    {
        if (!MediaTypeHeaderValue.TryParse(contentType, out MediaTypeHeaderValue? header))
        {
            return null;
        }

        string? mediaType = header.MediaType;
        if (mediaType is null || !s_formats.ContainsKey(mediaType))
        {
            return null;
        }

        return mediaType.ToLowerInvariant();
    }
}