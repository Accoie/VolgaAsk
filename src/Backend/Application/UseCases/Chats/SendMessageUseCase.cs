using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Chats;

/// <summary>Удерживает право на запись до завершения ответа, включая отмену и ошибки.</summary>
public sealed class SendMessageUseCase(
    IChatWriteLockRepository chatWriteLockRepository,
    IChatSnapshotRepository chatSnapshotRepository,
    GenerateReplyUseCase generateReply,
    ChatSettings settings)
{
    public async Task<ChatOperationResult> ExecuteAsync(
        ChatKey key,
        SendMessageCommand command,
        IChatResponseStream responseStream,
        CancellationToken cancellationToken)
    {
        if (command is { Mode: ChatMode.Revise, ReviseFile: null })
        {
            return ChatOperationResult.RevisionRequired;
        }

        ChatWriteLock writeLock = new(key, Guid.NewGuid(), DateTime.UtcNow + settings.AnswerTimeout + settings.LockGracePeriod);
        ChatOperationResult lockResult = await chatWriteLockRepository.AcquireWriteLockAsync(writeLock, cancellationToken);
        if (lockResult != ChatOperationResult.Completed)
        {
            return lockResult;
        }

        try
        {
            ChatSnapshot snapshot = await chatSnapshotRepository.LoadLockedChatSnapshotAsync(writeLock, cancellationToken);
            return await ValidateAndProcessMessageAsync(snapshot, command, responseStream, cancellationToken);
        }
        finally
        {
            await chatWriteLockRepository.ReleaseWriteLockAsync(writeLock);
        }
    }

    private async Task<ChatOperationResult> ValidateAndProcessMessageAsync(
        ChatSnapshot snapshot,
        SendMessageCommand command,
        IChatResponseStream responseStream,
        CancellationToken cancellationToken)
    {
        ChatDraft draft = snapshot.Chat.Draft ?? new ChatDraft();
        if (snapshot.LastTurnId != command.ExpectedTurnId || !IsActionAllowed(command, draft))
        {
            return ChatOperationResult.StaleChoice;
        }

        if (command.ReviseFile is { } revisionFileId)
        {
            if (!draft.IsEmpty || revisionFileId != snapshot.Chat.ActiveFileId)
            {
                return ChatOperationResult.StaleChoice;
            }
        }

        await StreamReplyAsync(new ReplyGenerationContext(snapshot, command, draft), responseStream, cancellationToken);
        return ChatOperationResult.Completed;
    }

    private async Task StreamReplyAsync(
        ReplyGenerationContext replyContext,
        IChatResponseStream responseStream,
        CancellationToken cancellationToken)
    {
        responseStream.Start();
        using CancellationTokenSource timeout = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        timeout.CancelAfter(settings.AnswerTimeout);
        try
        {
            await generateReply.ExecuteAsync(replyContext, responseStream, timeout.Token);
            Chat chat = replyContext.Snapshot.Chat;
            await responseStream.CompleteAsync(new ChatSummary(chat.Id, chat.Title, chat.UpdatedAt), cancellationToken);
        }
        catch (Exception error) when (!cancellationToken.IsCancellationRequested)
        {
            await responseStream.FailAsync(error, cancellationToken);
        }
    }

    private static bool IsActionAllowed(SendMessageCommand command, ChatDraft draft)
    {
        bool isDirectAnswer = command.Choice is null && command.ReviseFile is null;
        if (command.Mode is ChatMode.KeepDraft or ChatMode.ConfirmCancellation)
        {
            return draft.AwaitingCancellation && draft.Document != null && isDirectAnswer && command.SelectedTemplateId is null;
        }

        if (command.Mode == ChatMode.Document && command.SelectedTemplateId != null)
        {
            return isDirectAnswer;
        }

        if (command.SelectedTemplateId != null && command.Mode != ChatMode.Select)
        {
            return false;
        }

        bool isFormAction = command.Mode is ChatMode.Select or ChatMode.Confirm;
        if (!isFormAction)
        {
            bool isAwaitingChoice = draft.RoutingQuestion.Length > 0 && !command.ReviseFile.HasValue;
            return command.Choice is null || isAwaitingChoice;
        }

        if (!draft.CanAnswerForm || !isDirectAnswer)
        {
            return false;
        }

        if (command.Mode == ChatMode.Confirm)
        {
            return draft.State == DialogState.AwaitingGenerationConfirmation;
        }

        string label = command.Question.Trim();
        return draft.Options.Any(option => option.TemplateId == command.SelectedTemplateId && option.Label == label);
    }
}