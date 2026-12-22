using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Domain.ValueObjects;

namespace VolgaAsk.Application.Services.Documents;

public sealed class DocumentFormFiller(IDocumentGenerator documentGenerator, IDocumentProfileRepository documentProfileRepository)
{
    internal async Task<DocumentGenerationStep> SubmitFormStepAsync(Guid ownerId, DocumentGenerationRequest request, CancellationToken cancellationToken)
    {
        DocumentGenerationStep step = await documentGenerator.GenerateStepAsync(request, cancellationToken);
        return await FillRequestedFieldsAsync(ownerId, request, step, cancellationToken);
    }

    internal async Task<DocumentGenerationStep> FillRequestedFieldsAsync(Guid ownerId, DocumentGenerationRequest request, DocumentGenerationStep step, CancellationToken cancellationToken)
    {
        if (step.RequestedKeys is not { } requestedFieldKeys)
        {
            return step;
        }

        Dictionary<string, FieldValue> profileValues = [];
        if (requestedFieldKeys.Length > 0)
        {
            profileValues = await documentProfileRepository.LoadFieldValuesAsync(ownerId, requestedFieldKeys, cancellationToken);
        }

        DocumentGenerationRequest continuation = new(request.Question, step.Session, DocumentMode.Continue, profileValues);
        return await documentGenerator.GenerateStepAsync(continuation, cancellationToken);
    }
}