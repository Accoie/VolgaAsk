using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;

namespace VolgaAsk.Application.UseCases.Chats;

public sealed class ListChatsUseCase(IChatHistoryRepository chatHistoryRepository)
{
    public Task<List<ChatSummary>> ExecuteAsync(Guid ownerId, PaginationOptions window, CancellationToken cancellationToken)
    {
        return chatHistoryRepository.ListChatsAsync(ownerId, window, cancellationToken);
    }
}