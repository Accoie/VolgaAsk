using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Services.Chats;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Application.UseCases.Chats;

/// <summary>Ведёт один шаг диалога и сохраняет ответ вместе с готовым документом.</summary>
public sealed class GenerateReplyUseCase(
    RouteMessageUseCase routeMessage,
    StreamKnowledgeAnswerUseCase streamKnowledgeAnswer,
    IChatReplyGenerator chatReplyGenerator,
    ChatTurnWriter turnWriter,
    ChatSettings settings)
{
    public async Task ExecuteAsync(
        ReplyGenerationContext replyContext,
        IChatResponseStream responseStream,
        CancellationToken cancellationToken)
    {
        ConversationContext latestTopic = ConversationContext.SelectLatestTopic(replyContext.Snapshot.RecentTurns, settings.HistoryCharacters);
        MessageRoutingContext routingContext = CreateRoutingContext(replyContext, latestTopic);
        ChatRoute route = await routeMessage.ExecuteAsync(routingContext, cancellationToken);
        ConversationContext history = latestTopic.SelectContextFor(route.ContextKind);
        ChatReply reply = await GenerateAnswerAsync(route, routingContext, history, responseStream, cancellationToken);
        if (string.IsNullOrWhiteSpace(reply.Text))
        {
            throw new InvalidDataException("Отсутствует ответ на действие чата.");
        }

        TurnContent content = new(routingContext.Command.Question, reply.Text, reply.Sources, route.TurnKind, history.ParentTurnId);
        await turnWriter.SaveTurnAsync(replyContext.Snapshot, route, content, cancellationToken);
        if (route is not KnowledgeQuestionRoute)
        {
            await responseStream.WriteAsync(reply.Text, cancellationToken);
        }
    }

    private async Task<ChatReply> GenerateAnswerAsync(
        ChatRoute route,
        MessageRoutingContext context,
        ConversationContext history,
        IChatResponseStream responseStream,
        CancellationToken cancellationToken)
    {
        switch (route)
        {
            case KnowledgeQuestionRoute knowledge:
                KnowledgeAnswerContext request = new(context.Chat, knowledge.Plan, history.ParentTurnId, history.Turns);
                return await streamKnowledgeAnswer.ExecuteAsync(request, responseStream, cancellationToken);
            case ConversationRoute:
                ChatReplyRequest chatRequest = new(context.Command.Question, history.Turns);
                return new ChatReply(await chatReplyGenerator.GenerateAsync(chatRequest, cancellationToken));
            case DirectReplyRoute direct:
                return new ChatReply(direct.Answer);
            case DocumentRoute document:
                return new ChatReply(document.Step.Answer);
            default:
                throw new InvalidOperationException("Неизвестный маршрут чата.");
        }
    }

    private static MessageRoutingContext CreateRoutingContext(
        ReplyGenerationContext replyContext,
        ConversationContext latestTopic)
    {
        SendMessageCommand command = replyContext.Command with { Question = replyContext.Command.Question.Trim() };
        Chat chat = replyContext.Snapshot.Chat;
        ChatKey key = new(chat.OwnerId, chat.Id);
        return new MessageRoutingContext(key, command, replyContext.Draft, latestTopic.Turns);
    }
}