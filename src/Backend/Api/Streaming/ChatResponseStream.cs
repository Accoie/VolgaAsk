using System.Net.Mime;
using System.Text.Json;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Api.Streaming;

public sealed class ChatResponseStream(HttpResponse response, Guid chatId, ILogger<ChatResponseStream> logger) : IChatResponseStream
{
    private static readonly JsonSerializerOptions s_eventJson = new(CoreServiceJson.Options)
    {
        Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };

    void IChatResponseStream.Start()
    {
        response.ContentType = MediaTypeNames.Text.EventStream + "; charset=utf-8";
        response.Headers.CacheControl = "no-cache, no-store";
    }

    Task IChatResponseStream.WriteAsync(string text, CancellationToken cancellationToken)
    {
        return WriteChatEventAsync(StreamEventType.Token, text, cancellationToken);
    }

    Task IChatResponseStream.CompleteAsync(ChatSummary chat, CancellationToken cancellationToken)
    {
        return WriteChatEventAsync(StreamEventType.Done, "", cancellationToken, chat);
    }

    Task IChatResponseStream.FailAsync(Exception error, CancellationToken cancellationToken)
    {
        logger.LogWarning(error, "Ошибка ответа в чате {Id}", chatId);
        bool shouldExposeDetails = error is ChatServiceException or DocumentConflictException;
        string message = shouldExposeDetails ? error.Message : "Не удалось завершить ответ. Попробуйте ещё раз.";
        return WriteChatEventAsync(StreamEventType.Error, message, cancellationToken);
    }

    private async Task WriteChatEventAsync(
        StreamEventType type,
        string text,
        CancellationToken cancellationToken,
        ChatSummary? chat = null)
    {
        await response.WriteAsync($"data: {JsonSerializer.Serialize(new { type, text, chat }, s_eventJson)}\n\n", cancellationToken);
        await response.Body.FlushAsync(cancellationToken);
    }
}