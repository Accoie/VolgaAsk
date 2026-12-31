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
    StreamAnswerUseCase streamAnswer,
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
        ConversationContext relevantHistory = latestTopic.SelectContextFor(route.Question?.Kind);
        AnswerGenerationContext answerContext = new(routingContext.Chat, route, relevantHistory.ParentTurnId, relevantHistory.Turns);
        ChatReply reply = await streamAnswer.ExecuteAsync(answerContext, responseStream, cancellationToken);
        QuestionKind? kind = route.Question?.Kind ?? route.DirectReplyKind;
        TurnContent content = new(routingContext.Command.Question, reply.Text, reply.Sources, kind, relevantHistory.ParentTurnId);
        await turnWriter.SaveTurnAsync(replyContext.Snapshot, route, content, cancellationToken);
        if (route.Question is null)
        {
            await responseStream.WriteAsync(reply.Text, cancellationToken);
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