using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Ports.Chats;

public interface IChatHistoryRepository
{
    Task<List<ChatSummary>> ListChatsAsync(Guid ownerId, PaginationOptions window, CancellationToken cancellationToken);

    Task<ChatHistoryPage?> FindChatHistoryAsync(ChatKey key, ChatHistoryWindow page, CancellationToken cancellationToken);
}