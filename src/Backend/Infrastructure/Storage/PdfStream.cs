using System.Security.Cryptography;

namespace VolgaAsk.Infrastructure.Storage;

internal static class PdfStream
{
    internal const int CopyBufferBytes = 64 * 1024;

    internal static async Task CopyAsync(Stream pdf, Stream output, CancellationToken cancellationToken, IncrementalHash? checksum = null)
    {
        byte[] buffer = new byte[CopyBufferBytes];
        int size = 0;
        int bytesRead;
        while ((bytesRead = await pdf.ReadAsync(buffer, cancellationToken)) != 0)
        {
            size += bytesRead;
            if (size > IPdfFiles.MaxPdfBytes)
            {
                throw new InvalidDataException("Слишком большой файл PDF.");
            }

            await output.WriteAsync(buffer.AsMemory(0, bytesRead), cancellationToken);
            checksum?.AppendData(buffer, 0, bytesRead);
        }

        if (size == 0)
        {
            throw new InvalidDataException("Получен пустой файл PDF.");
        }
    }
}