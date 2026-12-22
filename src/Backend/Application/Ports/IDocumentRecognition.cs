namespace VolgaAsk;

public interface IDocumentRecognition
{
    Task<byte[]> RecognizeAsync(Stream stream, string contentType, CancellationToken cancellationToken);

    Task<byte[]> ExtractAsync(ExtractionInput input, CancellationToken cancellationToken);

    Task<byte[]> ValidateAsync(RecognitionInput input, CancellationToken cancellationToken);
}