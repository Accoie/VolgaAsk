using Moq;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Application.Services.Chats;
using VolgaAsk.Application.Services.Documents;
using VolgaAsk.Application.UseCases.Chats;
using VolgaAsk.Application.UseCases.Documents;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class ChatUseCaseTests
{
    private readonly Chat _chat = Chat.Start(Guid.NewGuid());
    private readonly TurnContent _turnContent = new("Заявление", "Готово", null, null, null);
    private readonly Mock<IChatWriteLockRepository> _chatWriteLockRepository = new(MockBehavior.Strict);
    private readonly Mock<IChatResponseStream> _responseStream = new(MockBehavior.Strict);

    [Fact]
    public void CompleteTurn_WhenNewDocumentStarts_ClearsPreviousActiveFile()
    {
        Guid first = GenerateDocumentFile();
        _chat.CompleteTurn(_turnContent with { Kind = QuestionKind.NewQuestion }, null, null, false);
        Assert.Equal(first, _chat.ActiveFileId);

        _chat.CompleteTurn(_turnContent, CreateDraft(), null, false);
        Assert.Null(_chat.ActiveFileId);
        _chat.CompleteTurn(_turnContent, null, null, false);
        Assert.Null(_chat.ActiveFileId);
        Assert.Equal(first, _chat.Turns.First().FileId);
        Assert.NotNull(_chat.Turns.First().Revision);
    }

    [Fact]
    public async Task ExecuteAsync_WhenRevisingArchivedFile_PreservesUnfinishedDraft()
    {
        Guid first = GenerateDocumentFile();
        ChatDraft draft = CreateDraft();
        _chat.CompleteTurn(_turnContent, draft, null, false);

        await AssertRejectedAsync(new SendMessageCommand("Изменить", ReviseFile: first, ExpectedTurnId: 2));

        Assert.Same(draft, _chat.Draft);
        Assert.Equal(2, _chat.Turns.Count);
    }

    [Fact]
    public async Task ExecuteAsync_WhenRevisingOlderFile_RejectsRevision()
    {
        Guid first = GenerateDocumentFile();
        Guid second = GenerateDocumentFile();

        await AssertRejectedAsync(new SendMessageCommand("Изменить", ReviseFile: first, ExpectedTurnId: 2));

        Assert.Equal(second, _chat.ActiveFileId);
    }

    [Fact]
    public async Task ExecuteAsync_WhenReplyIsStale_RejectsChoice()
    {
        ChatDraft draft = CreateDraft();
        _chat.CompleteTurn(_turnContent, draft, null, true);

        await AssertRejectedAsync(new SendMessageCommand("Ответ из другой вкладки", ExpectedTurnId: 1));

        Assert.Same(draft, _chat.Draft);
    }

    [Fact]
    public async Task ExecuteAsync_WhenSameTemplateIsSelected_PreservesDraftWithoutReloadingProfile()
    {
        ChatDraft draft = CreateDraft();
        MessageRoutingContext context = new(new ChatKey(_chat.OwnerId, _chat.Id), new SendMessageCommand("Заявление"), draft, []);
        Mock<IDocumentGenerator> generator = new(MockBehavior.Strict);
        DocumentSession selected = new() { TemplateId = draft.TemplateId };
        generator.Setup(service => service.GenerateStepAsync(It.Is<DocumentGenerationRequest>(request => request.PrepareOnly), default))
            .ReturnsAsync(new DocumentGenerationStep("", selected, DialogState.AwaitingDocument, null, ["name"]));
        DocumentFormFiller formFiller = new(generator.Object, new Mock<IDocumentProfileRepository>(MockBehavior.Strict).Object);
        StartDocumentUseCase startDocument = new(generator.Object, formFiller);

        ChatRoute result = await startDocument.ExecuteAsync(context, context.Command.Question, default);

        Assert.Same(draft.Document, result.Draft.Document);
        Assert.Equal(draft.Message, result.Answer);
        Assert.Single(generator.Invocations);
    }

    [Fact]
    public void SelectLatestTopic_WhenFollowingUpOnGeneralQuestion_KeepsOnlyThatConversation()
    {
        ConversationTurn general = new(8, "Напиши пример программы", "Пример на Python", QuestionKind.OutOfScope, null);
        ConversationTurn previous = new(7, "Какие сроки?", "В июне", QuestionKind.NewQuestion, null);

        ConversationContext topic = ConversationContext.SelectLatestTopic([general, previous], 500);

        Assert.Equal(general, Assert.Single(topic.Turns));
        Assert.Equal(general.Id, topic.SelectContextFor(QuestionKind.FollowUp).ParentTurnId);
        Assert.Empty(topic.SelectContextFor(QuestionKind.NewQuestion).Turns);
    }

    [Fact]
    public void SelectLatestTopic_WhenReplyExceedsLimit_PreservesQuestionAndSurrogatePairs()
    {
        ConversationTurn last = new(7, "Вопрос", "Да🙂", QuestionKind.NewQuestion, null);
        ConversationContext topic = ConversationContext.SelectLatestTopic([last], 9);

        Assert.Equal(7, topic.ParentTurnId);
        Assert.Equal("Да", Assert.Single(topic.Turns).Answer);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task RouteMessage_AfterGeneration_OnlySelectedFileEntersRevision(bool revise)
    {
        Guid fileId = GenerateDocumentFile();
        ChatKey key = new(_chat.OwnerId, _chat.Id);
        string text = revise ? "Смени причину обращения на покупку лекарств" : "фио сменить надо";
        SendMessageCommand command = new(text, ReviseFile: revise ? fileId : null);
        MessageRoutingContext context = new(key, command, new ChatDraft(), []);
        Mock<IChatIntentClassifier> classifier = new(MockBehavior.Strict);
        Mock<IChatRepository> chats = new(MockBehavior.Strict);
        DocumentSession previous = new() { State = DialogState.Generated };
        if (revise)
        {
            chats.Setup(repo => repo.FindActiveDocumentRevisionAsync(key.ChatId, fileId, default)).ReturnsAsync(previous);
        }
        else
        {
            classifier.Setup(service => service.ClassifyAsync(It.IsAny<IntentRequest>(), default))
                .ReturnsAsync(new IntentDecision(IntentAction.Document, ""));
        }

        Mock<IDocumentGenerator> generator = new(MockBehavior.Strict);
        DocumentMode mode = revise ? DocumentMode.Revise : DocumentMode.Start;
        DocumentGenerationRequest expected = new(text, revise ? previous : null, mode);
        DocumentSession next = new() { State = DialogState.CollectingData };
        generator.Setup(service => service.GenerateStepAsync(expected, default))
            .ReturnsAsync(new DocumentGenerationStep("Вопрос", next, next.State, null));
        DocumentFormFiller filler = new(generator.Object, Mock.Of<IDocumentProfileRepository>());
        RouteMessageUseCase route = new(
            classifier.Object,
            new StartDocumentUseCase(generator.Object, filler),
            new ContinueDocumentUseCase(filler),
            new ReviseDocumentUseCase(chats.Object, filler));

        await route.ExecuteAsync(context, default);

        generator.Verify(service => service.GenerateStepAsync(expected, default), Times.Once);
    }

    private static ChatDraft CreateDraft()
    {
        return new ChatDraft(new DocumentSession
        {
            TemplateId = "leave",
            State = DialogState.CollectingData,
            Message = "Дата начала?",
        });
    }

    private Guid GenerateDocumentFile()
    {
        Guid id = Guid.NewGuid();
        RecordedDocument document = new(id, false, "Заявление", new DocumentSession { State = DialogState.Generated });
        _chat.CompleteTurn(_turnContent, null, document, _chat.Turns.Count == 0);
        return id;
    }

    private async Task AssertRejectedAsync(SendMessageCommand command)
    {
        _chatWriteLockRepository.Setup(repository => repository.AcquireWriteLockAsync(It.IsAny<ChatWriteLock>(), default)).ReturnsAsync(ChatOperationResult.Completed);
        Mock<IChatSnapshotRepository> chatSnapshotRepository = new(MockBehavior.Strict);
        chatSnapshotRepository.Setup(repository => repository.LoadLockedChatSnapshotAsync(It.IsAny<ChatWriteLock>(), default)).ReturnsAsync(new ChatSnapshot(_chat, [], 2));
        _chatWriteLockRepository.Setup(repository => repository.ReleaseWriteLockAsync(It.IsAny<ChatWriteLock>())).Returns(Task.CompletedTask);
        ChatSettings settings = new();
        IDocumentGenerator generator = Mock.Of<IDocumentGenerator>();
        DocumentFormFiller formFiller = new(generator, Mock.Of<IDocumentProfileRepository>());
        RouteMessageUseCase routeMessage = new(
            Mock.Of<IChatIntentClassifier>(),
            new StartDocumentUseCase(generator, formFiller),
            new ContinueDocumentUseCase(formFiller),
            new ReviseDocumentUseCase(Mock.Of<IChatRepository>(), formFiller));
        StreamAnswerUseCase streamAnswer = new(Mock.Of<IQuestionAnswerProvider>(), Mock.Of<IChatAttachmentRepository>());
        ChatTurnWriter turnWriter = new(Mock.Of<IChatRepository>(), Mock.Of<IGeneratedDocumentStorage>(), Mock.Of<IOrphanedDocumentCleanup>());
        GenerateReplyUseCase generateReply = new(routeMessage, streamAnswer, turnWriter, settings);
        SendMessageUseCase sendMessage = new(_chatWriteLockRepository.Object, chatSnapshotRepository.Object, generateReply, settings);

        ChatOperationResult result = await sendMessage.ExecuteAsync(new ChatKey(_chat.OwnerId, _chat.Id), command, _responseStream.Object, default);

        Assert.Equal(ChatOperationResult.StaleChoice, result);
        Assert.Empty(_responseStream.Invocations);
        _chatWriteLockRepository.Verify(repository => repository.ReleaseWriteLockAsync(It.IsAny<ChatWriteLock>()), Times.Once);
    }
}