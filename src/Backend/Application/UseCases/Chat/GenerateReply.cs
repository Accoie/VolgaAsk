namespace VolgaAsk;

/// <summary>Ведёт один шаг диалога и сохраняет ответ вместе с готовым документом.</summary>
public sealed class GenerateReply(IChatRepository store, RouteMessage routing, StreamAnswer answers, IDocumentFiles files)
{
    public async Task GenerateAsync(MessageContext message, IChatOutput output, CancellationToken cancellationToken)
    {
        Conversation topic = Conversation.GetLatestTopic(Chat.GetRecentHistory(message.Snapshot.Recent));
        RoutingContext request = PrepareRequest(message, topic);
        ChatRoute route = await routing.RouteAsync(request, cancellationToken);
        Conversation context = topic.SelectContextFor(route.Question?.Kind);
        AnswerContext answerContext = new(request.Chat, context.ParentId, context.Entries);
        ChatReply reply = await answers.ResolveAsync(route, answerContext, output, cancellationToken);
        TurnContent content = new(request.Input.Question, reply.Text, reply.Sources, route.Question?.Kind, context.ParentId);
        await PersistAsync(message.Snapshot, route, content, cancellationToken);
        if (route.Question is null)
        {
            await output.WriteAsync(reply.Text, cancellationToken);
        }
    }

    private static RoutingContext PrepareRequest(MessageContext message, Conversation topic)
    {
        Ask input = message.Input with { Question = message.Input.Question.Trim() };
        Chat chat = message.Snapshot.Chat;
        ChatKey key = new(chat.OwnerId, chat.Id);
        Guid? previous = message.Draft.RoutingQuestion.Length == 0 ? message.Snapshot.PreviousFileId : null;
        return new RoutingContext(key, input, message.Draft, previous, topic.Entries);
    }

    private async Task PersistAsync(ChatSnapshot snapshot, ChatRoute route, TurnContent content, CancellationToken cancellationToken)
    {
        Chat chat = snapshot.Chat;
        Guid? fileId = null;
        try
        {
            if (route.Document?.File is { } file)
            {
                fileId = Guid.NewGuid();
                await files.SaveAsync(chat.Id, fileId.Value, file.Content, cancellationToken);
            }

            ChatDraft? draft = route.Draft.IsEmpty ? null : route.Draft;
            RecordedDocument? document = Describe(route.Document, fileId);
            chat.Complete(content, draft, document, snapshot.Recent.Count == 0);
            await store.CommitAsync(cancellationToken);
        }
        catch
        {
            if (fileId.HasValue)
            {
                await store.CleanupUncommittedAsync(chat.Id, fileId.Value);
            }

            throw;
        }
    }

    private static RecordedDocument? Describe(DocumentStep? step, Guid? fileId)
    {
        if (step is null)
        {
            return null;
        }

        DocumentSession? revision = fileId.HasValue ? step.Session : null;
        return new(fileId, step.State == DialogState.AwaitingGenerationConfirmation, step.File?.Title, revision);
    }
}