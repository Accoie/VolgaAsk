namespace VolgaAsk;

public sealed class FillDocument(IDocumentGenerator generator, IDocumentProfile profiles, IChatRepository chats)
{
    public async Task<ChatRoute> StartAsync(RoutingContext context, string question, CancellationToken cancellationToken)
    {
        ChatDraft draft = context.Draft with { RoutingQuestion = "" };
        DocumentRequest request = new(question, null, DocumentMode.Start, PrepareOnly: draft.TemplateId != null);
        DocumentStep step = await generator.SendAsync(request, cancellationToken);
        if (draft.TemplateId != null && step.Session.TemplateId == draft.TemplateId && step.RequestedKeys != null)
        {
            return Resume(draft, "");
        }

        ChatDraft selectedDraft = new ChatDraft(step.Session);
        bool hasNoCandidates = step.State == DialogState.AwaitingDocument &&
            selectedDraft.TemplateId == null && selectedDraft.Options.Length == 0;
        if (hasNoCandidates)
        {
            return new ChatRoute(draft, step.Answer);
        }

        DocumentStep result = await CompleteProfileAsync(context.Chat.Owner, request, step, cancellationToken);
        return BuildDocumentRoute(result);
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
        Guid activeFileId = context.ActiveFileId ?? throw new DocumentConflictException("Документ больше не активен.");
        DocumentSession revision = await chats.FindRevisionAsync(context.Chat.Id, activeFileId, cancellationToken)
            ?? throw new DocumentConflictException("Документ недоступен для правки.");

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
        return await CompleteProfileAsync(owner, request, step, cancellationToken);
    }

    private async Task<DocumentStep> CompleteProfileAsync(Guid owner, DocumentRequest request, DocumentStep step, CancellationToken cancellationToken)
    {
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