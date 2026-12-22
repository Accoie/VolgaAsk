using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.Services.Documents;

internal static class DocumentRouteFactory
{
    internal static ChatRoute ResumeDocument(ChatDraft draft, string reply)
    {
        ChatDraft resumed = draft with { Paused = false, RoutingQuestion = "" };
        string answer = draft.Message;
        if (!string.IsNullOrWhiteSpace(reply))
        {
            answer = reply + "\n\n" + draft.Message;
        }

        if (draft.Document is { State: DialogState.AwaitingGenerationConfirmation } session)
        {
            DocumentGenerationStep confirmation = new(answer, session, session.State, null);
            return CreateDocumentRoute(confirmation);
        }

        return new ChatRoute(resumed, answer);
    }

    internal static ChatRoute CreateDocumentRoute(DocumentGenerationStep step)
    {
        bool isDocumentClosed = step.State is DialogState.Generated or DialogState.Cancelled;
        ChatDraft draft = isDocumentClosed ? new ChatDraft() : new ChatDraft(step.Session);
        return new ChatRoute(draft, step.Answer, Document: step);
    }
}