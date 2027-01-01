using System.Net;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json.Nodes;

using Moq;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Infrastructure.Clients;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class ChatHttpContractTests
{
    [Fact]
    public async Task GenerateAsync_SendsRequestAcceptedByChatService()
    {
        ConversationTurn previous = new(2, "Что ты умеешь?", "Поиск", QuestionKind.Conversation, 1);
        ChatReplyRequest request = new("А ещё?", [previous]);
        JsonNode? expected = JsonNode.Parse(ReadContract("chat-request.json"));
        ContractHandler handler = new("/chat", JsonContent.Create("Ответ"));
        ChatReplyGenerator generator = new(CreateClients(CoreHttpClientNames.ChatService, handler));

        string reply = await generator.GenerateAsync(request, default);

        Assert.True(JsonNode.DeepEquals(expected, handler.Body));
        Assert.Equal("Ответ", reply);
    }

    [Fact]
    public async Task ClassifyAsync_ReadsFollowUpFromIntentRouter()
    {
        StringContent response = new(ReadContract("intent-decision.json"), Encoding.UTF8, "application/json");
        ContractHandler handler = new("/intent", response);
        ChatIntentClassifier classifier = new(CreateClients(CoreHttpClientNames.IntentRouter, handler));
        ConversationTurn previous = new(1, "Как начисляют баллы?", "По правилам", QuestionKind.NewQuestion, null);
        IntentRequest request = new("А на экзамене?", ChatMode.Auto, [previous], null, null, "", false, "");

        IntentDecision decision = await classifier.ClassifyAsync(request, default);

        Assert.Equal(IntentAction.KnowledgeQuestion, decision.Action);
        Assert.Equal(QuestionKind.FollowUp, decision.QuestionKind);
        Assert.Equal("Как начисляют баллы? А на экзамене?", decision.SearchQuery);
    }

    private static string ReadContract(string fileName) => File.ReadAllText(Path.Combine(AppContext.BaseDirectory, fileName));

    private static IHttpClientFactory CreateClients(string name, HttpMessageHandler handler)
    {
        Mock<IHttpClientFactory> clients = new(MockBehavior.Strict);
        clients.Setup(factory => factory.CreateClient(name)).Returns(() => new HttpClient(handler) { BaseAddress = new Uri("http://test/") });
        return clients.Object;
    }

    private sealed class ContractHandler(string path, HttpContent response) : HttpMessageHandler
    {
        public JsonNode? Body { get; private set; }

        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            Assert.Equal(HttpMethod.Post, request.Method);
            Assert.Equal(path, request.RequestUri?.AbsolutePath);
            Body = await request.Content!.ReadFromJsonAsync<JsonNode>(cancellationToken);
            return new HttpResponseMessage(HttpStatusCode.OK) { Content = response };
        }
    }
}