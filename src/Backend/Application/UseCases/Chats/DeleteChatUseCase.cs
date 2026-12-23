using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Chats;

public sealed class DeleteChatUseCase(IChatRepository chatRepository, IGeneratedDocumentStorage documentStorage)
{
    public async Task<ChatOperationResult> ExecuteAsync(ChatKey key, CancellationToken cancellationToken)
    {
        ChatOperationResult result = await chatRepository.DeleteChatAsync(key, cancellationToken);
        if (result == ChatOperationResult.Completed)
        {
            documentStorage.DeleteChatFiles(key.ChatId);
        }

        return result;
    }
}