using Moq;
using Xunit;

namespace VolgaAsk.Tests;

public sealed class ChatTests
{
    private readonly Chat chat = Chat.Start(Guid.NewGuid());
    private readonly TurnContent content = new("Заявление", "Готово", null, null, null);
    private readonly Mock<IChatProcessing> processing = new(MockBehavior.Strict);
    private readonly Mock<IChatOutput> output = new(MockBehavior.Strict);

    [Fact]
    public void QuestionsPreserveTheActiveFileUntilAnotherDocumentIsStarted()
    {
        Guid first = GenerateFile();
        chat.Complete(content with { Kind = QuestionKind.NewQuestion }, null, null, false);
        Assert.Equal(first, chat.ActiveFileId);

        chat.Complete(content, NewDraft(), null, false);
        Assert.Null(chat.ActiveFileId);
        chat.Complete(content, null, null, false);
        Assert.Null(chat.ActiveFileId);
        Assert.Equal(first, chat.Turns.First().FileId);
        Assert.NotNull(chat.Turns.First().Revision);
    }

    [Fact]
    public async Task ArchivedFileCannotReplaceAnUnfinishedDraft()
    {
        Guid first = GenerateFile();
        ChatDraft draft = NewDraft();
        chat.Complete(content, draft, null, false);

        await AssertRejectedAsync(new Ask("Изменить", ReviseFile: first, ExpectedTurnId: 2));

        Assert.Same(draft, chat.Draft);
        Assert.Equal(2, chat.Turns.Count);
    }

    [Fact]
    public async Task OnlyLatestGeneratedFileCanBeRevised()
    {
        Guid first = GenerateFile();
        Guid second = GenerateFile();

        await AssertRejectedAsync(new Ask("Изменить", ReviseFile: first, ExpectedTurnId: 2));

        Assert.Equal(second, chat.ActiveFileId);
    }

    [Fact]
    public async Task StaleReplyCannotAnswerTheNextQuestion()
    {
        ChatDraft draft = NewDraft();
        chat.Complete(content, draft, null, true);

        await AssertRejectedAsync(new Ask("Ответ из другой вкладки", ExpectedTurnId: 1));

        Assert.Same(draft, chat.Draft);
    }

    [Fact]
    public async Task SelectingSameTemplateKeepsValuesWithoutLoadingProfileAgain()
    {
        ChatDraft draft = NewDraft();
        RoutingContext context = new(new ChatKey(chat.OwnerId, chat.Id), new Ask("Заявление"), draft, null, []);
        Mock<IDocumentGenerator> generator = new(MockBehavior.Strict);
        DocumentSession selected = new() { TemplateId = draft.TemplateId };
        generator.Setup(service => service.SendAsync(It.Is<DocumentRequest>(request => request.PrepareOnly), default))
            .ReturnsAsync(new DocumentStep("", selected, DialogState.AwaitingDocument, null, ["name"]));
        FillDocument documents = new(generator.Object, new Mock<IDocumentProfile>(MockBehavior.Strict).Object, Mock.Of<IChatRepository>());

        ChatRoute result = await documents.StartAsync(context, context.Input.Question, default);

        Assert.Same(draft.Document, result.Draft.Document);
        Assert.Equal(draft.Message, result.Answer);
        Assert.Single(generator.Invocations);
    }

    [Fact]
    public void LongReplyKeepsPreviousQuestionAndDoesNotSplitSurrogatePairs()
    {
        HistoryEntry last = new(7, "Вопрос", "Да🙂", QuestionKind.NewQuestion, null);
        Conversation topic = Conversation.GetLatestTopic([last], 9);

        Assert.Equal(7, topic.ParentId);
        Assert.Equal("Да", Assert.Single(topic.Entries).Answer);
    }

    private static ChatDraft NewDraft()
    {
        return new ChatDraft(new DocumentSession
        {
            TemplateId = "leave",
            State = DialogState.CollectingData,
            Message = "Дата начала?",
        });
    }

    private Guid GenerateFile()
    {
        Guid id = Guid.NewGuid();
        RecordedDocument document = new(id, false, "Заявление", new DocumentSession { State = DialogState.Generated });
        chat.Complete(content, null, document, chat.Turns.Count == 0);
        return id;
    }

    private async Task AssertRejectedAsync(Ask input)
    {
        processing.Setup(store => store.AcquireAsync(It.IsAny<ChatProcessingLock>(), default)).ReturnsAsync(ChatOutcome.Completed);
        processing.Setup(store => store.LoadAsync(It.IsAny<ChatProcessingLock>(), default)).ReturnsAsync(new ChatSnapshot(chat, [], 2));
        processing.Setup(store => store.ReleaseAsync(It.IsAny<ChatProcessingLock>())).Returns(Task.CompletedTask);
        ChatSettings settings = new();
        FillDocument documents = new(Mock.Of<IDocumentGenerator>(), Mock.Of<IDocumentProfile>(), Mock.Of<IChatRepository>());
        RouteMessage routing = new(Mock.Of<IIntentClassifier>(), documents);
        StreamAnswer answers = new(Mock.Of<IAnswerProvider>(), Mock.Of<IChatAttachments>());
        GenerateReply generation = new(Mock.Of<IChatRepository>(), routing, answers, Mock.Of<IDocumentFiles>(), settings);
        SendMessage send = new(processing.Object, generation, settings);

        ChatOutcome result = await send.ExecuteAsync(new ChatKey(chat.OwnerId, chat.Id), input, output.Object, default);

        Assert.Equal(ChatOutcome.StaleChoice, result);
        Assert.Empty(output.Invocations);
        processing.Verify(store => store.ReleaseAsync(It.IsAny<ChatProcessingLock>()), Times.Once);
    }
}