namespace VolgaAsk;

/// <summary>Удерживает право на запись до завершения ответа, включая отмену и ошибки.</summary>
public sealed class SendMessage(IChatProcessing processing, IChatRepository store, GenerateReply generation)
{
    private static readonly TimeSpan AnswerTimeout = TimeSpan.FromMinutes(10);
    private static readonly TimeSpan ProcessingLockDuration = AnswerTimeout + TimeSpan.FromMinutes(1);

    public async Task<ChatOutcome> ExecuteAsync(ChatKey key, Ask input, IChatOutput output, CancellationToken cancellationToken)
    {
        if (input.Mode == ChatMode.Revise && !input.ReviseFile.HasValue)
        {
            return ChatOutcome.RevisionRequired;
        }

        ChatProcessingLock processingLock = new(key, Guid.NewGuid(), DateTime.UtcNow + ProcessingLockDuration);
        ChatOutcome acquired = await processing.AcquireAsync(processingLock, cancellationToken);
        if (acquired != ChatOutcome.Completed)
        {
            return acquired;
        }

        try
        {
            ChatSnapshot chat = await processing.LoadAsync(processingLock, input.Mode == ChatMode.Auto, cancellationToken);
            return await ProcessAsync(chat, input, output, cancellationToken);
        }
        finally
        {
            await processing.ReleaseAsync(processingLock);
        }
    }

    private async Task<ChatOutcome> ProcessAsync(ChatSnapshot chat, Ask input, IChatOutput output, CancellationToken cancellationToken)
    {
        ChatDraft draft = chat.Chat.Draft ?? new ChatDraft();
        if (!IsActionAllowed(input, draft))
        {
            return ChatOutcome.StaleChoice;
        }

        if (input.ReviseFile is Guid file)
        {
            DocumentSession? revision = await store.FindRevisionAsync(chat.Chat.Id, file, cancellationToken);
            if (revision is null)
            {
                return ChatOutcome.Missing;
            }

            draft = new ChatDraft(revision);
            input = input with { Mode = ChatMode.Revise };
        }

        await StreamAsync(new MessageContext(chat, input, draft), output, cancellationToken);
        return ChatOutcome.Completed;
    }

    private async Task StreamAsync(MessageContext message, IChatOutput output, CancellationToken cancellationToken)
    {
        output.Start();
        using CancellationTokenSource timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(AnswerTimeout);
        try
        {
            await generation.GenerateAsync(message, output, timeout.Token);
            Chat chat = message.Snapshot.Chat;
            await output.CompleteAsync(new ChatInfo(chat.Id, chat.Title, chat.UpdatedAt), cancellationToken);
        }
        catch (Exception error) when (!cancellationToken.IsCancellationRequested)
        {
            await output.FailAsync(error, cancellationToken);
        }
    }

    private static bool IsActionAllowed(Ask input, ChatDraft draft)
    {
        if (input.SelectedTemplateId != null && input.Mode != ChatMode.Select)
        {
            return false;
        }

        bool formAction = input.Mode is ChatMode.Select or ChatMode.Confirm;
        if (!formAction)
        {
            bool awaitingChoice = draft.RoutingQuestion.Length > 0 && !input.ReviseFile.HasValue;
            return input.Choice is null || awaitingChoice;
        }

        bool directAnswer = input.Choice is null && input.ReviseFile is null;
        if (!draft.CanAnswerForm || !directAnswer)
        {
            return false;
        }

        if (input.Mode == ChatMode.Confirm)
        {
            return draft.State == DialogState.AwaitingGenerationConfirmation;
        }

        string label = input.Question.Trim();
        return draft.Options.Any(option => option.TemplateId == input.SelectedTemplateId && option.Label == label);
    }
}