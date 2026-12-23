using System.Security.Cryptography;

using VolgaAsk.Application.Contracts;

namespace VolgaAsk.Infrastructure.Storage;

internal static class PdfStreamCopier
{
    internal const int CopyBufferSizeBytes = 64 * 1024;

    internal static async Task CopyWithSizeLimitAsync(Stream pdf, Stream output, CancellationToken cancellationToken, IncrementalHash? checksum = null)
    {
        byte[] buffer = new byte[CopyBufferSizeBytes];
        int totalBytes = 0;
        int bytesRead;
        while ((bytesRead = await pdf.ReadAsync(buffer, cancellationToken)) != 0)
        {
            totalBytes += bytesRead;
            if (totalBytes > DocumentUploadRules.MaxKnowledgePdfBytes)
            {
                throw new InvalidDataException("Слишком большой файл PDF.");
            }

            await output.WriteAsync(buffer.AsMemory(0, bytesRead), cancellationToken);
            checksum?.AppendData(buffer, 0, bytesRead);
        }

        if (totalBytes == 0)
        {
            throw new InvalidDataException("Получен пустой файл PDF.");
        }
    }
}