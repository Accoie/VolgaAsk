using VolgaAsk.Application.Contracts.Recognition;

namespace VolgaAsk.Application.Ports.Recognition;

public interface IDocumentRecognitionClient
{
    Task<byte[]> RecognizeDocumentAsync(Stream stream, string contentType, CancellationToken cancellationToken);

    Task<byte[]> ExtractFieldsAsync(ExtractRecognitionFieldsRequest input, CancellationToken cancellationToken);

    Task<byte[]> ValidateRecognitionAsync(RecognitionFieldsRequest input, CancellationToken cancellationToken);
}