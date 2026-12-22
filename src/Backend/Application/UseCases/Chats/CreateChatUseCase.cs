using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Repositories;

namespace VolgaAsk.Application.UseCases.Chats;

public sealed class CreateChatUseCase(IChatRepository chatRepository)
{
    public async Task<ChatSummary> ExecuteAsync(Guid ownerId, CancellationToken cancellationToken)
    {
        Chat chat = Chat.Start(ownerId);
        await chatRepository.AddChatAsync(chat, cancellationToken);
        return new(chat.Id, chat.Title, chat.UpdatedAt);
    }
}