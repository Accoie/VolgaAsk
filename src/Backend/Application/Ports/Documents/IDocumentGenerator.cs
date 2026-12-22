using VolgaAsk.Application.Contracts.Chat;

namespace VolgaAsk.Application.Ports.Documents;

public interface IDocumentGenerator
{
    Task<DocumentGenerationStep> GenerateStepAsync(DocumentGenerationRequest payload, CancellationToken cancellationToken);
}