using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Chats;

public sealed class DeleteChatUseCase(IChatRepository chatRepository, IGeneratedDocumentStorage documentStorage)
{
    public async Task<ChatOperationResult> ExecuteAsync(Guid ownerId, Guid id, CancellationToken cancellationToken)
    {
        ChatOperationResult result = await chatRepository.DeleteChatAsync(new ChatKey(ownerId, id), cancellationToken);
        if (result == ChatOperationResult.Completed)
        {
            documentStorage.DeleteChatFiles(id);
        }

        return result;
    }
}