using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Ports.Documents;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Application.Ports.Recognition;
using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Application.Services.Accounts;
using VolgaAsk.Application.Services.Chats;
using VolgaAsk.Application.Services.Documents;
using VolgaAsk.Application.Services.Knowledge;
using VolgaAsk.Application.UseCases.Accounts;
using VolgaAsk.Application.UseCases.Chats;
using VolgaAsk.Application.UseCases.Documents;
using VolgaAsk.Application.UseCases.Knowledge;
using VolgaAsk.Application.UseCases.Recognition;
using VolgaAsk.Application.UseCases.Templates;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Infrastructure.Clients;
using VolgaAsk.Infrastructure.Persistence.Accounts;
using VolgaAsk.Infrastructure.Persistence.Chats;
using VolgaAsk.Infrastructure.Persistence.Knowledge;
using VolgaAsk.Infrastructure.Persistence.Profiles;
using VolgaAsk.Infrastructure.Persistence.Recognition;
using VolgaAsk.Infrastructure.Storage;

namespace VolgaAsk.Api.Bindings;

internal static class UseCaseBindings
{
    internal static void AddUseCases(this IServiceCollection services, IConfiguration configuration)
    {
        ChatSettings settings = configuration.GetSection("Chat").Get<ChatSettings>() ?? new ChatSettings();
        settings.Validate();
        services.AddSingleton(settings);

        AddAccounts(services);
        AddTemplates(services);
        AddChatPersistence(services);
        AddChat(services);
        AddDocuments(services);
        AddRecognition(services);
        AddKnowledgeBase(services);
    }

    private static void AddAccounts(IServiceCollection services)
    {
        services.AddScoped<AccountProfileWriter>();
        services.AddScoped<IAccountRepository, AccountRepository>();
        services.AddScoped<IAccountReadRepository, AccountReadRepository>();
        services.AddScoped<CurrentAccountContext>();
        services.AddScoped<SignInAccountUseCase>();
        services.AddScoped<GetAccountProfileUseCase>();
        services.AddScoped<ValidateSessionUseCase>();
        services.AddScoped<SearchAccountsUseCase>();
        services.AddScoped<CreateAccountUseCase>();
        services.AddScoped<ChangeAccountAccessUseCase>();
        services.AddScoped<ChangeAccountRoleUseCase>();
    }

    private static void AddTemplates(IServiceCollection services)
    {
        services.AddScoped<RegisterTemplateUseCase>();
        services.AddScoped<IPublishedTemplateReader, PublishedTemplateReader>();
        services.AddScoped<ITemplateEditor, TemplateEditor>();
        services.AddScoped<ITemplateFieldCatalog, TemplateFieldCatalog>();
    }

    private static void AddChatPersistence(IServiceCollection services)
    {
        services.AddScoped<ChatTurnWriter>();
        services.AddScoped<IChatHistoryRepository, ChatHistoryRepository>();
        services.AddScoped<IChatRepository, ChatRepository>();
        services.AddScoped<IChatWriteLockRepository, ChatWriteLockRepository>();
        services.AddScoped<IChatSnapshotRepository, ChatSnapshotRepository>();
        services.AddScoped<IChatAttachmentRepository, ChatAttachmentRepository>();
    }

    private static void AddChat(IServiceCollection services)
    {
        services.AddScoped<IChatReplyGenerator, ChatReplyGenerator>();
        services.AddScoped<IChatIntentClassifier, ChatIntentClassifier>();
        services.AddScoped<StreamKnowledgeAnswerUseCase>();
        services.AddScoped<RouteMessageUseCase>();
        services.AddScoped<GenerateReplyUseCase>();
        services.AddScoped<SendMessageUseCase>();
        services.AddScoped<GetChatSuggestionsUseCase>();
        services.AddScoped<ListChatTemplatesUseCase>();
        services.AddScoped<ListChatsUseCase>();
        services.AddScoped<CreateChatUseCase>();
        services.AddScoped<GetChatHistoryUseCase>();
        services.AddScoped<DeleteChatUseCase>();
    }

    private static void AddDocuments(IServiceCollection services)
    {
        services.AddScoped<IDocumentProfileRepository, DocumentProfileRepository>();
        services.AddSingleton<IGeneratedDocumentStorage, GeneratedDocumentStorage>();
        services.AddScoped<IOrphanedDocumentCleanup, OrphanedDocumentCleanup>();
        services.AddScoped<IDocumentGenerator, DocumentGenerator>();
        services.AddScoped<DocumentFormFiller>();
        services.AddScoped<RequestDocumentCancellationUseCase>();
        services.AddScoped<StartDocumentUseCase>();
        services.AddScoped<ContinueDocumentUseCase>();
        services.AddScoped<ReviseDocumentUseCase>();
        services.AddScoped<FindSourceFileUseCase>();
        services.AddScoped<DownloadDocumentUseCase>();
        services.AddScoped<RequestDocumentReviewUseCase>();
        services.AddScoped<GetDocumentReviewUseCase>();
    }

    private static void AddRecognition(IServiceCollection services)
    {
        services.AddScoped<IRecognitionRepository, RecognitionRepository>();
        services.AddScoped<IRecognitionReadRepository, RecognitionReadRepository>();
        services.AddScoped<IDocumentRecognitionClient, DocumentRecognitionClient>();
        services.AddScoped<ListRecognitionsUseCase>();
        services.AddScoped<GetRecognitionDetailsUseCase>();
        services.AddScoped<GetRecognitionSourceUseCase>();
        services.AddScoped<DeleteRecognitionUseCase>();
        services.AddScoped<ClearRecognitionArchiveUseCase>();
        services.AddScoped<IRecognitionFieldValidator, RecognitionFieldValidator>();
        services.AddScoped<ConfirmRecognitionUseCase>();
    }

    private static void AddKnowledgeBase(IServiceCollection services)
    {
        services.AddScoped<IKnowledgeRepository, KnowledgeRepository>();
        services.AddScoped<KnowledgeDocumentSearch>();
        services.AddScoped<IKnowledgeReadRepository, KnowledgeReadRepository>();
        services.AddScoped<IKnowledgeDocumentTitleRepository, KnowledgeDocumentTitleRepository>();
        services.AddScoped<IDocumentActualizerClient, DocumentActualizerClient>();
        services.AddSingleton<IPdfFileStorage, PdfFileStorage>();
        services.AddScoped<IOrphanedPdfCleanup, OrphanedPdfCleanup>();
        services.AddScoped<KnowledgeDocumentRegistrar>();
        services.AddScoped<ImportPortalDocumentUseCase>();
        services.AddScoped<UploadKnowledgeDocumentUseCase>();
        services.AddScoped<ListAmendmentTargetsUseCase>();
        services.AddScoped<GetKnowledgePageUseCase>();
        services.AddScoped<ListKnowledgeDocumentsUseCase>();
        services.AddScoped<GetPortalCatalogUseCase>();
        services.AddScoped<RefreshPortalCatalogUseCase>();
        services.AddScoped<PreviewPortalDocumentUseCase>();
        services.AddScoped<OpenKnowledgeDocumentUseCase>();
        services.AddScoped<RequestKnowledgeDocumentDeletionUseCase>();
    }
}