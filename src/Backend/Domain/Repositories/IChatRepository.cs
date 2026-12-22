using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Domain.Repositories;

public interface IChatRepository
{
    Task AddChatAsync(Chat chat, CancellationToken cancellationToken);

    Task<ChatOperationResult> DeleteChatAsync(ChatKey key, CancellationToken cancellationToken);

    Task<DocumentSession?> FindActiveDocumentRevisionAsync(Guid chatId, Guid fileId, CancellationToken cancellationToken);

    Task SaveChatChangesAsync(CancellationToken cancellationToken);
}