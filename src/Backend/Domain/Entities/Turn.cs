using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

namespace VolgaAsk.Domain.Entities;

public sealed class Turn
{
    public Turn(Guid chatId, string question, string answer)
    {
        ChatId = chatId;
        Question = question;
        Answer = answer;
    }

    public QuestionKind? Kind { get; init; }

    public long? ParentTurnId { get; init; }

    public long Id { get; private set; }

    public Guid ChatId { get; private set; }

    public string Question { get; private set; }

    public string Answer { get; private set; }

    public Guid? FileId { get; private set; }

    public string? DocumentTitle { get; private set; }

    public ReviewState ReviewState { get; private set; }

    public string? Report { get; private set; }

    public bool AwaitingConfirmation { get; private set; }

    public AnswerSource[]? Sources { get; init; }

    public DocumentSession? Revision { get; private set; }

    public void AuthorizeExternalReview()
    {
        if (Revision is null || FileId is null)
        {
            throw new InvalidOperationException("Для проверки требуется готовый документ.");
        }

        Revision = Revision with { AllowExternalReview = true };
    }

    public void RecordDocumentStep(RecordedDocument step, Guid? fileId)
    {
        AwaitingConfirmation = step.AwaitingConfirmation;
        FileId = fileId;
        DocumentTitle = step.Title;
        if (fileId.HasValue)
        {
            Revision = step.Revision is null ? null : step.Revision with { AllowExternalReview = false };
        }
    }
}