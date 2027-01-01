using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Services.Chats;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Chats;

public sealed class GetChatHistoryUseCase(IChatHistoryRepository chatHistoryRepository)
{
    public async Task<List<ChatTurnResponse>?> ExecuteAsync(
        ChatKey key,
        ChatHistoryWindow window,
        CancellationToken cancellationToken)
    {
        ChatHistoryPage? chat = await chatHistoryRepository.FindChatHistoryAsync(key, window, cancellationToken);
        if (chat is null)
        {
            return null;
        }

        // Хранилище возвращает новые сообщения первыми. Только последнее содержит активные действия.
        List<ChatTurnResponse> messages = new(chat.Turns.Count);
        ChatDraft? draft = chat.Draft;
        Guid? activeFileId = chat.ActiveFileId;
        foreach (ChatHistoryEntry turn in chat.Turns)
        {
            messages.Add(CreateTurnResponse(key, turn, draft, activeFileId));
            draft = null;
            activeFileId = null;
        }

        messages.Reverse();
        return messages;
    }

    private static ChatTurnResponse CreateTurnResponse(ChatKey key, ChatHistoryEntry turn, ChatDraft? draft, Guid? activeFileId)
    {
        return new ChatTurnResponse(
            turn.Id,
            key.ChatId,
            turn.Question,
            turn.Answer,
            turn.FileId,
            turn.DocumentTitle,
            turn.ReviewReport,
            turn.ReviewState,
            turn.IsAwaitingConfirmation && draft?.CanAnswerForm == true,
            draft?.RoutingQuestion.Length > 0,
            draft?.Options ?? [],
            AnswerSourceGrouper.GroupByDocument(turn.Sources),
            activeFileId,
            turn.ShowTemplateCatalog,
            draft?.AwaitingCancellation == true);
    }
}