namespace VolgaAsk;

public sealed class ChatHistory(IChatHistory store, IDocumentFiles files)
{
    public Task<List<ChatInfo>> ListAsync(Guid owner, ListWindow window, CancellationToken cancellationToken)
    {
        return store.ListAsync(owner, window, cancellationToken);
    }

    public async Task<ChatInfo> CreateAsync(Guid owner, CancellationToken cancellationToken)
    {
        Chat chat = Chat.Start(owner);
        await store.AddAsync(chat, cancellationToken);
        return new(chat.Id, chat.Title, chat.UpdatedAt);
    }

    public async Task<List<ChatTurn>?> ReadAsync(ChatKey key, HistoryWindow window, CancellationToken cancellationToken)
    {
        HistoryPage? chat = await store.FindHistoryAsync(key, window, cancellationToken);
        if (chat is null)
        {
            return null;
        }

        // Хранилище возвращает новые сообщения первыми. Только последнее содержит активные действия.
        List<ChatTurn> messages = new(chat.Turns.Count);
        ChatDraft? draft = chat.Draft;
        Guid? activeFileId = chat.ActiveFileId;
        foreach (HistoryTurn turn in chat.Turns)
        {
            messages.Add(Present(key, turn, draft, activeFileId));
            draft = null;
            activeFileId = null;
        }

        messages.Reverse();
        return messages;
    }

    public async Task<ChatOutcome> DeleteAsync(Guid owner, Guid id, CancellationToken cancellationToken)
    {
        ChatOutcome result = await store.DeleteAsync(new ChatKey(owner, id), cancellationToken);
        if (result == ChatOutcome.Completed)
        {
            files.Clear(id);
        }

        return result;
    }

    private static ChatTurn Present(ChatKey key, HistoryTurn turn, ChatDraft? draft, Guid? activeFileId)
    {
        return new ChatTurn(
            turn.Id,
            key.Id,
            turn.Question,
            turn.Answer,
            turn.FileId,
            turn.Title,
            turn.Report,
            turn.ReviewState,
            turn.Confirmation && draft?.CanAnswerForm == true,
            draft?.RoutingQuestion.Length > 0,
            draft?.Options ?? [],
            GroupSources.ReadSources(turn.Sources),
            activeFileId);
    }
}