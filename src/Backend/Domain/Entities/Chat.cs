using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Domain.Entities;

public sealed class Chat
{
    public Guid? ActiveFileId { get; private set; }

    public Guid Id { get; private set; } = Guid.NewGuid();

    public Guid OwnerId { get; private set; }

    public string Title { get; private set; } = "Новый чат";

    public DateTime UpdatedAt { get; private set; } = DateTime.UtcNow;

    public List<Turn> Turns { get; private set; } = new();

    public ChatDraft? Draft { get; private set; }

    public Guid? ProcessingToken { get; set; }

    public DateTime? ProcessingUntil { get; set; }

    public static Chat Start(Guid ownerId)
    {
        return new() { OwnerId = ownerId };
    }

    public Turn CompleteTurn(TurnContent content, ChatDraft? draft, RecordedDocument? recordedDocument, bool isFirstMessage)
    {
        if (isFirstMessage)
        {
            Title = string.Concat(content.Question.EnumerateRunes().Take(64));
        }

        Turn turn = new(Id, content.Question, content.Answer)
        {
            Sources = content.Sources,
            Kind = content.Kind,
            ParentTurnId = content.ParentTurnId,
        };
        Draft = draft;
        if (draft?.Document != null || recordedDocument?.FileId != null)
        {
            ActiveFileId = recordedDocument?.FileId;
        }

        if (recordedDocument != null)
        {
            turn.RecordDocumentStep(recordedDocument, recordedDocument.FileId);
        }

        Turns.Add(turn);
        UpdatedAt = DateTime.UtcNow;
        return turn;
    }
}