namespace VolgaAsk.Infrastructure.Clients;

public static class CoreHttpClientNames
{
    public const string DocumentActualizer = "document-actualizer";
    public const string DocumentGenerator = "generator";
    public const string DocumentRecognizer = "document-recognizer";
    public const string ChatService = "chat-service";
    public const string IntentRouter = "intent-router";
    public const string TemplateManagement = "template-management";

    public static IReadOnlyList<string> All { get; } =
        [ChatService, DocumentActualizer, DocumentGenerator, DocumentRecognizer, IntentRouter, TemplateManagement];
}