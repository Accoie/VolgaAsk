using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Services.Documents;

internal static class DocumentRouteFactory
{
    internal static ChatRoute ResumeDocument(ChatDraft draft)
    {
        ChatDraft resumed = draft with { Paused = false, RoutingQuestion = "" };
        string answer = draft.Message;
        if (draft.Document is { State: DialogState.AwaitingGenerationConfirmation } session)
        {
            DocumentGenerationStep confirmation = new(answer, session, session.State, null);
            return CreateDocumentRoute(confirmation);
        }

        return new DirectReplyRoute(resumed, answer);
    }

    internal static ChatRoute CreateDocumentRoute(DocumentGenerationStep step)
    {
        bool isDocumentClosed = step.State is DialogState.Generated or DialogState.Cancelled;
        ChatDraft draft = isDocumentClosed ? new ChatDraft() : new ChatDraft(step.Session);
        return new DocumentRoute(draft, step);
    }
}