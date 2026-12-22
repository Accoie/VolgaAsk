using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Application.Services.Chats;

public sealed class ChatTurnWriter(
    IChatRepository chatRepository,
    IGeneratedDocumentStorage documentStorage,
    IOrphanedDocumentCleanup documentCleanup)
{
    internal async Task SaveTurnAsync(
        ChatSnapshot snapshot,
        ChatRoute route,
        TurnContent content,
        CancellationToken cancellationToken)
    {
        Chat chat = snapshot.Chat;
        Guid? fileId = null;
        try
        {
            if (route.Document?.File is { } file)
            {
                fileId = Guid.NewGuid();
                await documentStorage.SaveDocumentAsync(chat.Id, fileId.Value, file.Content, cancellationToken);
            }

            ChatDraft? draft = route.Draft.IsEmpty ? null : route.Draft;
            RecordedDocument? document = CreateDocumentRecord(route.Document, fileId);
            chat.CompleteTurn(content, draft, document, snapshot.LastTurnId == null);
            await chatRepository.SaveChatChangesAsync(cancellationToken);
        }
        catch
        {
            if (fileId.HasValue)
            {
                await documentCleanup.RemoveUnreferencedDocumentAsync(chat.Id, fileId.Value);
            }

            throw;
        }
    }

    private static RecordedDocument? CreateDocumentRecord(DocumentGenerationStep? step, Guid? fileId)
    {
        if (step is null)
        {
            return null;
        }

        DocumentSession? revision = fileId.HasValue ? step.Session : null;
        return new(fileId, step.State == DialogState.AwaitingGenerationConfirmation, step.File?.Title, revision);
    }
}