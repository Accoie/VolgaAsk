using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage.ValueConversion;

using Moq;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Application.Services.Chats;
using VolgaAsk.Application.Services.Documents;
using VolgaAsk.Application.UseCases.Chats;
using VolgaAsk.Application.UseCases.Documents;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Domain.ValueObjects.Documents;
using VolgaAsk.Infrastructure.Persistence;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class ChatUseCaseTests
{
    private static readonly AssistantMessageOptions s_messages = new()
    {
        TemplateSelection = "Выберите бланк",
        Cancellation = "Отменено",
        CancellationPrompt = "Прекратить оформление?",
        NamedCancellationPrompt = "Прекратить оформление «{title}»?",
        Clarification = "Что вы хотите сделать?",
    };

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
        StartDocumentUseCase startDocument = new(generator.Object, formFiller, Mock.Of<IPublishedTemplateReader>());

        ChatRoute result = await startDocument.ExecuteAsync(context, context.Command.Question, default);

        Assert.Same(draft.Document, result.Draft.Document);
        Assert.Equal(draft.Message, Assert.IsType<DirectReplyRoute>(result).Answer);
        Assert.Single(generator.Invocations);
    }

    [Fact]
    public void SelectLatestTopic_WhenStoredKindWasRetired_KeepsReplyAsConversation()
    {
        ConversationTurn previous = new(1, "Что ты умеешь?", "Поиск", (QuestionKind)8, null);

        ConversationContext history = ConversationContext.SelectLatestTopic([previous], 500);

        Assert.Equal(previous with { Kind = QuestionKind.Conversation }, Assert.Single(history.Turns));
    }

    [Fact]
    public void SelectLatestTopic_WhenFollowingUpOnGeneralQuestion_KeepsOnlyThatConversation()
    {
        ConversationTurn general = new(8, "Напиши пример программы", "Пример на Python", QuestionKind.Conversation, null);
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
                .ReturnsAsync(new IntentDecision(IntentAction.Document));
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
            s_messages,
            new RequestDocumentCancellationUseCase(Mock.Of<IPublishedTemplateReader>(), s_messages),
            new StartDocumentUseCase(generator.Object, filler, Mock.Of<IPublishedTemplateReader>()),
            new ContinueDocumentUseCase(filler),
            new ReviseDocumentUseCase(chats.Object, filler));

        await route.ExecuteAsync(context, default);

        generator.Verify(service => service.GenerateStepAsync(expected, default), Times.Once);
    }

    [Fact]
    public async Task GenerateReply_ThirdConversationMessage_IncludesBothPreviousTurns()
    {
        Mock<IChatReplyGenerator> generator = new();
        List<ChatReplyRequest> requests = [];
        generator.Setup(service => service.GenerateAsync(It.IsAny<ChatReplyRequest>(), default))
            .Callback<ChatReplyRequest, CancellationToken>((request, _) => requests.Add(request))
            .ReturnsAsync("Пример");
        List<ConversationTurn> history = [];
        foreach (string question in new[] { "Напиши программу", "А на C++?", "Добавь ввод имени" })
        {
            QuestionKind kind = history.Count == 0 ? QuestionKind.NewQuestion : QuestionKind.FollowUp;
            GenerateReplyUseCase generateReply = CreateReplyUseCase(new IntentDecision(IntentAction.Chat, QuestionKind: kind), generator.Object);
            ChatSnapshot snapshot = new(_chat, history, history.FirstOrDefault()?.Id);
            ReplyGenerationContext context = new(snapshot, new SendMessageCommand(question), new ChatDraft());
            await generateReply.ExecuteAsync(context, Mock.Of<IChatResponseStream>(), default);
            Turn turn = _chat.Turns.Last();
            history.Insert(0, new ConversationTurn(history.Count + 1, question, turn.Answer, turn.Kind, turn.ParentTurnId));
        }

        Assert.Equal(["Напиши программу", "А на C++?"], requests.Last().History.Select(turn => turn.Question));
        Assert.Equal(2, _chat.Turns.Last().ParentTurnId);
    }

    [Theory]
    [InlineData(QuestionKind.SmallTalk, QuestionKind.SmallTalk)]
    [InlineData(QuestionKind.NewQuestion, QuestionKind.Conversation)]
    public async Task RouteMessage_Conversation_PreservesDraft(QuestionKind questionKind, QuestionKind expected)
    {
        ChatDraft draft = CreateDraft();
        ChatRoute result = await RouteAsync(draft, new IntentDecision(IntentAction.Chat, QuestionKind: questionKind));

        ConversationRoute conversation = Assert.IsType<ConversationRoute>(result);
        Assert.Same(draft.Document, conversation.Draft.Document);
        Assert.True(conversation.Draft.Paused);
        Assert.Equal(expected, conversation.TurnKind);
    }

    [Fact]
    public async Task RouteMessage_ListTemplates_ShowsCatalogWithoutGeneratingText()
    {
        ChatRoute result = await RouteAsync(CreateDraft(), new IntentDecision(IntentAction.ListTemplates));

        Assert.Equal(s_messages.TemplateSelection, Assert.IsType<DirectReplyRoute>(result).Answer);
        Assert.Equal(QuestionKind.TemplateCatalog, result.TurnKind);
        Assert.True(result.Draft.Paused);
    }

    [Fact]
    public async Task RouteMessage_Cancel_RequiresExplicitConfirmation()
    {
        ChatDraft draft = CreateDraft();
        ChatRoute result = await RouteAsync(draft, new IntentDecision(IntentAction.Cancel));

        Assert.Same(draft.Document, result.Draft.Document);
        Assert.True(result.Draft.AwaitingCancellation);
        Assert.False(result.Draft.CanAnswerForm);
        Assert.Equal(s_messages.CancellationPrompt, Assert.IsType<DirectReplyRoute>(result).Answer);
    }

    [Theory]
    [InlineData(ChatMode.KeepDraft)]
    [InlineData(ChatMode.ConfirmCancellation)]
    public async Task SendMessage_CancellationButtonWithoutPendingPrompt_IsRejected(ChatMode mode)
    {
        await AssertRejectedAsync(new SendMessageCommand("Выбор", mode, ExpectedTurnId: 2));
    }

    [Fact]
    public async Task RouteMessage_GeneratorRequestsCancellation_PreservesOriginalForm()
    {
        ChatDraft draft = CreateDraft();
        DocumentSession cancelled = new() { State = DialogState.Cancelled };
        Mock<IDocumentGenerator> generator = new(MockBehavior.Strict);
        generator.Setup(service => service.GenerateStepAsync(It.IsAny<DocumentGenerationRequest>(), default))
            .ReturnsAsync(new DocumentGenerationStep("Отменено", cancelled, DialogState.Cancelled, null));
        IntentDecision decision = new(IntentAction.ContinueDocument, HasFormInput: true);
        RouteMessageUseCase route = CreateRouteForDecision(decision, generator.Object);
        MessageRoutingContext context = new(new ChatKey(_chat.OwnerId, _chat.Id), new SendMessageCommand("А"), draft, []);

        ChatRoute prompt = await route.ExecuteAsync(context, default);

        Assert.Same(draft.Document, prompt.Draft.Document);
        Assert.True(prompt.Draft.AwaitingCancellation);
        Assert.Equal(s_messages.CancellationPrompt, Assert.IsType<DirectReplyRoute>(prompt).Answer);
    }

    [Fact]
    public async Task GetHistory_AfterReload_OnlyLastTurnOffersCancellation()
    {
        ChatDraft draft = CreateDraft();
        TemplateCandidate template = new("leave", "Академический отпуск", "", []);
        Mock<IPublishedTemplateReader> templates = new();
        templates.Setup(reader => reader.ListPublishedAsync(default)).ReturnsAsync([template]);
        RequestDocumentCancellationUseCase cancel = new(templates.Object, s_messages);
        DirectReplyRoute prompt = await cancel.ExecuteAsync(draft, default);
        Assert.Contains(template.Title, prompt.Answer);

        using ApplicationDbContext database = PostgresTestDatabase.CreateContext();
        ValueConverter converter = database.Model.FindEntityType(typeof(Chat))!
            .FindProperty(nameof(Chat.Draft))!
            .GetValueConverter()!;
        ChatDraft restored = Assert.IsType<ChatDraft>(converter.ConvertFromProvider(converter.ConvertToProvider(prompt.Draft)));
        ChatKey key = new(_chat.OwnerId, _chat.Id);
        ChatHistoryEntry latest = new(2, "Отмена", prompt.Answer, null, null, null, ReviewState.NotRequested, false, null);
        ChatHistoryEntry previous = latest with { Id = 1, Answer = draft.Message };
        Mock<IChatHistoryRepository> repository = new();
        repository.Setup(service => service.FindChatHistoryAsync(key, new ChatHistoryWindow(), default))
            .ReturnsAsync(new ChatHistoryPage(restored, null, [latest, previous]));
        GetChatHistoryUseCase history = new(repository.Object);

        List<ChatTurnResponse>? turns = await history.ExecuteAsync(key, new ChatHistoryWindow(), default);

        Assert.NotNull(turns);
        Assert.False(turns.First().AwaitingCancellation);
        Assert.True(turns.Last().AwaitingCancellation);
        Assert.Equal(draft.Message, restored.Message);
    }

    [Fact]
    public async Task RouteMessage_KeepDraft_ReturnsToPreviousField()
    {
        ChatDraft draft = CreateDraft();
        ChatRoute prompt = await RouteAsync(draft, new IntentDecision(IntentAction.Cancel));
        ChatRoute result = await ChooseCancellationActionAsync(prompt.Draft, ChatMode.KeepDraft);

        Assert.Same(draft.Document, result.Draft.Document);
        Assert.False(result.Draft.AwaitingCancellation);
        Assert.True(result.Draft.CanAnswerForm);
        Assert.Equal(draft.Message, Assert.IsType<DirectReplyRoute>(result).Answer);
    }

    [Fact]
    public async Task RouteMessage_ConfirmCancellation_ClearsDraft()
    {
        ChatRoute prompt = await RouteAsync(CreateDraft(), new IntentDecision(IntentAction.Cancel));
        ChatRoute result = await ChooseCancellationActionAsync(prompt.Draft, ChatMode.ConfirmCancellation);

        Assert.True(result.Draft.IsEmpty);
        Assert.Equal(s_messages.Cancellation, Assert.IsType<DirectReplyRoute>(result).Answer);
    }

    [Fact]
    public async Task RouteMessage_Clarify_RetainsOriginalQuestion()
    {
        ChatDraft draft = CreateDraft();
        ChatRoute result = await RouteAsync(draft, new IntentDecision(IntentAction.Clarify));

        Assert.Same(draft.Document, result.Draft.Document);
        Assert.Equal("Реплика", result.Draft.RoutingQuestion);
        Assert.Equal(s_messages.Clarification, Assert.IsType<DirectReplyRoute>(result).Answer);
    }

    [Fact]
    public async Task RouteMessage_ResumeAfterChat_RestoresDraftQuestion()
    {
        ChatRoute chat = await RouteAsync(CreateDraft(), new IntentDecision(IntentAction.Chat));
        ChatRoute resumed = await RouteAsync(chat.Draft, new IntentDecision(IntentAction.ContinueDocument));

        Assert.False(resumed.Draft.Paused);
        Assert.Equal(chat.Draft.Message, Assert.IsType<DirectReplyRoute>(resumed).Answer);
    }

    [Fact]
    public async Task GenerateReply_ChatFailure_DoesNotSaveOrPauseDraft()
    {
        ChatDraft draft = CreateDraft();
        _chat.CompleteTurn(_turnContent, draft, null, true);
        Mock<IChatReplyGenerator> generator = new();
        generator.Setup(service => service.GenerateAsync(It.IsAny<ChatReplyRequest>(), default))
            .ThrowsAsync(new ChatServiceException("Недоступен"));
        GenerateReplyUseCase generate = CreateReplyUseCase(new IntentDecision(IntentAction.Chat), generator.Object);
        ReplyGenerationContext context = new(new ChatSnapshot(_chat, [], 1), new SendMessageCommand("Привет"), draft);

        await Assert.ThrowsAsync<ChatServiceException>(() => generate.ExecuteAsync(context, _responseStream.Object, default));

        Assert.Same(draft, _chat.Draft);
        Assert.Single(_chat.Turns);
        Assert.Empty(_responseStream.Invocations);
    }

    [Fact]
    public async Task GenerateReply_ConversationFollowUp_ReceivesHistory()
    {
        ConversationTurn previous = new(1, "Что ты умеешь?", "Поиск", QuestionKind.Conversation, null);
        Mock<IChatReplyGenerator> generator = new(MockBehavior.Strict);
        generator.Setup(service => service.GenerateAsync(
            It.Is<ChatReplyRequest>(request => request.History.Single() == previous && request.Question == "А ещё?"),
            default)).ReturnsAsync("Распознавание");
        IntentDecision decision = new(IntentAction.Chat, QuestionKind: QuestionKind.FollowUp);
        GenerateReplyUseCase generate = CreateReplyUseCase(decision, generator.Object);
        SendMessageCommand command = new("А ещё?");
        ReplyGenerationContext context = new(new ChatSnapshot(_chat, [previous], 1), command, new ChatDraft());

        await generate.ExecuteAsync(context, Mock.Of<IChatResponseStream>(), default);

        Turn turn = Assert.Single(_chat.Turns);
        Assert.Equal(previous.Id, turn.ParentTurnId);
        Assert.Equal(QuestionKind.Conversation, turn.Kind);
    }

    [Fact]
    public async Task RouteMessage_NewKnowledgeQuestion_DoesNotReuseConversation()
    {
        ConversationTurn previous = new(1, "Напиши код", "Пример", QuestionKind.Conversation, null);
        ConversationContext history = ConversationContext.SelectLatestTopic([previous], 500);
        ChatRoute result = await RouteAsync(CreateDraft(), new IntentDecision(IntentAction.KnowledgeQuestion));

        Assert.IsType<KnowledgeQuestionRoute>(result);
        Assert.Empty(history.SelectContextFor(result.ContextKind).Turns);
    }

    [Fact]
    public async Task StartDocument_UnpublishedTemplate_RejectsStaleSelection()
    {
        Mock<IPublishedTemplateReader> catalog = new();
        catalog.Setup(reader => reader.ListPublishedAsync(default)).ReturnsAsync([]);
        IDocumentGenerator generator = new Mock<IDocumentGenerator>(MockBehavior.Strict).Object;
        DocumentFormFiller filler = new(generator, Mock.Of<IDocumentProfileRepository>());
        StartDocumentUseCase start = new(generator, filler, catalog.Object);
        SendMessageCommand command = new("Справка", ChatMode.Document, SelectedTemplateId: "old");
        MessageRoutingContext context = new(new ChatKey(_chat.OwnerId, _chat.Id), command, CreateDraft(), []);

        await Assert.ThrowsAsync<ChatServiceException>(() => start.ExecuteAsync(context, command.Question, default));
    }

    [Fact]
    public async Task RouteMessage_CatalogSelection_UsesPublishedRevisionWithoutClassification()
    {
        TemplateCandidate template = new("study__v2", "Справка", "", []);
        Mock<IPublishedTemplateReader> catalog = new();
        catalog.Setup(reader => reader.ListPublishedAsync(default)).ReturnsAsync([template]);
        SendMessageCommand command = new(template.Title, ChatMode.Document, SelectedTemplateId: template.Id);
        MessageRoutingContext context = new(new ChatKey(_chat.OwnerId, _chat.Id), command, new ChatDraft(), []);
        Mock<IDocumentGenerator> generator = new(MockBehavior.Strict);
        DocumentSession session = new() { TemplateId = template.Id, State = DialogState.CollectingData };
        generator.Setup(service => service.GenerateStepAsync(
            It.Is<DocumentGenerationRequest>(request => request.Mode == DocumentMode.Select &&
                request.SelectedTemplateId == template.Id && request.Session!.Candidates.Single().Id == template.Id),
            default))
            .ReturnsAsync(new DocumentGenerationStep("Вопрос", session, session.State, null));
        DocumentFormFiller filler = new(generator.Object, Mock.Of<IDocumentProfileRepository>());
        RouteMessageUseCase route = new(
            new Mock<IChatIntentClassifier>(MockBehavior.Strict).Object,
            s_messages,
            new RequestDocumentCancellationUseCase(Mock.Of<IPublishedTemplateReader>(), s_messages),
            new StartDocumentUseCase(generator.Object, filler, catalog.Object),
            new ContinueDocumentUseCase(filler),
            new ReviseDocumentUseCase(Mock.Of<IChatRepository>(), filler));

        ChatRoute result = await route.ExecuteAsync(context, default);

        Assert.Equal(template.Id, result.Draft.TemplateId);
    }

    [Fact]
    public async Task ContinueDocument_WithoutFieldInput_RepeatsDraftQuestionWithoutCallingGenerator()
    {
        ChatDraft draft = CreateDraft() with { Paused = true };
        ChatKey key = new(_chat.OwnerId, _chat.Id);
        MessageRoutingContext context = new(key, new SendMessageCommand("Продолжим"), draft, []);
        RouteMessageUseCase route = CreateRouteForDecision(new IntentDecision(IntentAction.ContinueDocument));

        ChatRoute result = await route.ExecuteAsync(context, default);

        Assert.Same(draft.Document, result.Draft.Document);
        Assert.False(result.Draft.Paused);
        Assert.Equal(draft.Message, Assert.IsType<DirectReplyRoute>(result).Answer);
    }

    private static GenerateReplyUseCase CreateReplyUseCase(IntentDecision decision, IChatReplyGenerator generator)
    {
        StreamKnowledgeAnswerUseCase stream = new(
            new Mock<IQuestionAnswerProvider>(MockBehavior.Strict).Object,
            Mock.Of<IChatAttachmentRepository>());
        ChatTurnWriter writer = new(
            Mock.Of<IChatRepository>(),
            Mock.Of<IGeneratedDocumentStorage>(),
            Mock.Of<IOrphanedDocumentCleanup>());
        return new GenerateReplyUseCase(CreateRouteForDecision(decision), stream, generator, writer, new ChatSettings());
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
        GenerateReplyUseCase generateReply = CreateReplyUseCase(new IntentDecision(IntentAction.Chat), Mock.Of<IChatReplyGenerator>());
        SendMessageUseCase sendMessage = new(_chatWriteLockRepository.Object, chatSnapshotRepository.Object, generateReply, settings);

        ChatOperationResult result = await sendMessage.ExecuteAsync(new ChatKey(_chat.OwnerId, _chat.Id), command, _responseStream.Object, default);

        Assert.Equal(ChatOperationResult.StaleChoice, result);
        Assert.Empty(_responseStream.Invocations);
        _chatWriteLockRepository.Verify(repository => repository.ReleaseWriteLockAsync(It.IsAny<ChatWriteLock>()), Times.Once);
    }

    private static RouteMessageUseCase CreateRouteForDecision(IntentDecision decision, IDocumentGenerator? documentGenerator = null)
    {
        Mock<IChatIntentClassifier> classifier = new();
        classifier.Setup(service => service.ClassifyAsync(It.IsAny<IntentRequest>(), default))
            .ReturnsAsync(decision);
        IDocumentGenerator generator = documentGenerator ?? new Mock<IDocumentGenerator>(MockBehavior.Strict).Object;
        DocumentFormFiller filler = new(generator, Mock.Of<IDocumentProfileRepository>());
        return new RouteMessageUseCase(
            classifier.Object,
            s_messages,
            new RequestDocumentCancellationUseCase(Mock.Of<IPublishedTemplateReader>(), s_messages),
            new StartDocumentUseCase(generator, filler, Mock.Of<IPublishedTemplateReader>()),
            new ContinueDocumentUseCase(filler),
            new ReviseDocumentUseCase(Mock.Of<IChatRepository>(), filler));
    }

    private Task<ChatRoute> ChooseCancellationActionAsync(ChatDraft draft, ChatMode mode)
    {
        MessageRoutingContext context = new(new ChatKey(_chat.OwnerId, _chat.Id), new SendMessageCommand("Выбор", mode), draft, []);
        return CreateRouteForDecision(new IntentDecision(IntentAction.Cancel)).ExecuteAsync(context, default);
    }

    private Task<ChatRoute> RouteAsync(ChatDraft draft, IntentDecision decision)
    {
        MessageRoutingContext context = new(new ChatKey(_chat.OwnerId, _chat.Id), new SendMessageCommand("Реплика"), draft, []);
        return CreateRouteForDecision(decision).ExecuteAsync(context, default);
    }
}