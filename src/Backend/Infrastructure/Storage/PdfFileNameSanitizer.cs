using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;

using VolgaAsk.Application.Contracts;

namespace VolgaAsk.Infrastructure.Storage;

internal static class PdfFileNameSanitizer
{
    private const int MaxDownloadStemBytes = 240;
    private const string InvalidFilenameCharacters = "<>:\"/\\|?*";
    private const string DefaultPdfFilename = "document" + DocumentUploadRules.PdfExtension;
    private const string ReservedDevicePattern = @"^(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])$";
    private static readonly Regex s_reservedDeviceName = new(
        ReservedDevicePattern,
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    public static string SanitizeForMetadata(string originalName)
    {
        string basename = originalName[(originalName.LastIndexOfAny(['/', '\\']) + 1)..].Trim();
        string sanitized = string.Concat(basename.Select(character => IsUnsafe(character) ? '_' : character)).TrimEnd('.', ' ');
        return sanitized.Length == 0 ? DefaultPdfFilename : sanitized;
    }

    public static string SanitizeForDownload(string originalName)
    {
        string name = SanitizeForMetadata(originalName);
        string stem = DocumentUploadRules.IsPdf(name) ? name[..^DocumentUploadRules.PdfExtension.Length] : name;
        StringBuilder boundedStem = new StringBuilder();
        int bytesRemaining = MaxDownloadStemBytes;
        foreach (Rune rune in stem.EnumerateRunes())
        {
            if (rune.Utf8SequenceLength > bytesRemaining)
            {
                break;
            }

            boundedStem.Append(rune.ToString());
            bytesRemaining -= rune.Utf8SequenceLength;
        }

        string downloadStem = boundedStem.ToString().TrimEnd('.', ' ');
        string deviceName = downloadStem.Split('.', 2)[0].TrimEnd();
        return downloadStem.Length == 0 || s_reservedDeviceName.IsMatch(deviceName)
            ? DefaultPdfFilename : downloadStem + DocumentUploadRules.PdfExtension;
    }

    private static bool IsUnsafe(char character)
    {
        if (char.IsControl(character) || InvalidFilenameCharacters.Contains(character))
        {
            return true;
        }

        return char.GetUnicodeCategory(character) == UnicodeCategory.Format;
    }
}