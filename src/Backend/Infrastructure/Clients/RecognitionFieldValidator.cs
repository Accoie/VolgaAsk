using System.Text.Json;

using VolgaAsk.Application.Contracts.Recognition;
using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Domain.ValueObjects.Recognition;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Clients;

public sealed class RecognitionFieldValidator(IDocumentRecognitionClient recognizer) : IRecognitionFieldValidator
{
    public async Task<FieldValidationResult> ValidateFieldsAsync(RecognitionFields fields, CancellationToken cancellationToken)
    {
        RecognitionFieldsRequest request = new(fields.TemplateId, fields.Revision, fields.Values);
        byte[] response = await recognizer.ValidateRecognitionAsync(request, cancellationToken);
        return JsonSerializer.Deserialize<FieldValidationResult>(response, CoreServiceJson.Options)
            ?? throw new InvalidDataException("Сервис распознавания не вернул результат проверки полей.");
    }
}