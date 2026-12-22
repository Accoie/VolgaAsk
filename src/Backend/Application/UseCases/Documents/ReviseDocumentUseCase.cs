using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Services.Documents;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Application.UseCases.Documents;

public sealed class ReviseDocumentUseCase(IChatRepository chatRepository, DocumentFormFiller formFiller)
{
    public async Task<ChatRoute> ExecuteAsync(MessageRoutingContext context, CancellationToken cancellationToken)
    {
        Guid activeFileId = context.ActiveFileId ?? throw new DocumentConflictException("Документ больше не активен.");
        DocumentSession revision = await chatRepository.FindActiveDocumentRevisionAsync(context.Chat.ChatId, activeFileId, cancellationToken)
            ?? throw new DocumentConflictException("Документ недоступен для правки.");

        DocumentGenerationRequest request = new(context.Command.Question, revision, DocumentMode.Revise);
        DocumentGenerationStep step = await formFiller.SubmitFormStepAsync(context.Chat.OwnerId, request, cancellationToken);
        return DocumentRouteFactory.CreateDocumentRoute(step);
    }
}