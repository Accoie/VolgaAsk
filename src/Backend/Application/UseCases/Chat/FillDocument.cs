namespace VolgaAsk;

public sealed class FillDocument(IDocumentGenerator generator, IDocumentProfile profiles, IChatRepository chats)
{
    public async Task<ChatRoute> StartAsync(RoutingContext context, string question, CancellationToken cancellationToken)
    {
        ChatDraft draft = context.Draft with { RoutingQuestion = "" };
        DocumentRequest request = new(question, null, DocumentMode.Start);
        DocumentStep step = await ProcessMessageAsync(context.Chat.Owner, request, cancellationToken);
        if (draft.TemplateId is not { } currentTemplateId)
        {
            return BuildDocumentRoute(step);
        }

        ChatDraft selectedDraft = new ChatDraft(step.Session);
        bool hasNoCandidates = step.State == DialogState.AwaitingDocument && selectedDraft.Options.Length == 0;
        if (hasNoCandidates)
        {
            return new ChatRoute(draft, step.Answer);
        }

        if (selectedDraft.TemplateId == currentTemplateId)
        {
            return Resume(draft, "");
        }

        return BuildDocumentRoute(step);
    }

    public async Task<ChatRoute> ContinueAsync(RoutingContext context, CancellationToken cancellationToken)
    {
        Ask input = context.Input;
        bool explicitSelection = input.Choice.HasValue || input.Mode == ChatMode.Document;
        string answer = explicitSelection ? context.BuildQuestionWithTopic("") : input.Question;
        DocumentMode mode = ResolveFormMode(input.Mode);
        DocumentRequest request = new(answer, context.Draft.Document, mode, SelectedTemplateId: input.SelectedTemplateId);
        DocumentStep step = await ProcessMessageAsync(context.Chat.Owner, request, cancellationToken);
        return BuildDocumentRoute(step);
    }

    public async Task<ChatRoute> ReviseAsync(RoutingContext context, CancellationToken cancellationToken)
    {
        DocumentSession? revision = context.Draft.Document;
        if (context.PreviousFileId is Guid fileId && context.Input.Mode != ChatMode.Revise)
        {
            revision = await chats.FindRevisionAsync(context.Chat.Id, fileId, cancellationToken);
        }

        DocumentRequest request = new(context.Input.Question, revision, DocumentMode.Revise);
        DocumentStep step = await ProcessMessageAsync(context.Chat.Owner, request, cancellationToken);
        return BuildDocumentRoute(step);
    }

    public static ChatRoute Resume(ChatDraft draft, string reply)
    {
        ChatDraft resumed = draft with { Paused = false, RoutingQuestion = "" };
        string answer = draft.Message;
        if (!string.IsNullOrWhiteSpace(reply))
        {
            answer = reply + "\n\n" + draft.Message;
        }

        if (draft.Document is { State: DialogState.AwaitingGenerationConfirmation } session)
        {
            DocumentStep confirmation = new(answer, session, session.State, null);
            return BuildDocumentRoute(confirmation);
        }

        return new ChatRoute(resumed, answer);
    }

    private async Task<DocumentStep> ProcessMessageAsync(Guid owner, DocumentRequest request, CancellationToken cancellationToken)
    {
        DocumentStep step = await generator.SendAsync(request, cancellationToken);
        if (step.RequestedKeys is not { } keys)
        {
            return step;
        }

        Dictionary<string, FieldValue> profile = [];
        if (keys.Length > 0)
        {
            profile = await profiles.LoadAsync(owner, keys, cancellationToken);
        }

        DocumentRequest continuation = new(request.Question, step.Session, DocumentMode.Continue, profile);
        return await generator.SendAsync(continuation, cancellationToken);
    }

    private static ChatRoute BuildDocumentRoute(DocumentStep step)
    {
        bool finished = step.State is DialogState.Generated or DialogState.Cancelled;
        ChatDraft draft = finished ? new ChatDraft() : new ChatDraft(step.Session);
        return new ChatRoute(draft, step.Answer, Document: step);
    }

    private static DocumentMode ResolveFormMode(ChatMode mode)
    {
        return mode switch
        {
            ChatMode.Select => DocumentMode.Select,
            ChatMode.Confirm => DocumentMode.Confirm,
            _ => DocumentMode.Continue,
        };
    }
}