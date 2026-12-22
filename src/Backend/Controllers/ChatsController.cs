using System.Text.Json;

using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk;

[ApiController]
[Route("api/chats")]
public sealed class ChatsController(ChatHistory history, SendMessage sendMessage, ILogger<ChatsController> logger) : ControllerBase, IChatOutput
{
    private static readonly JsonSerializerOptions EventJson = new(ServiceJson.Options)
    {
        Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };

    [HttpGet("suggestions")]
    public Task<SuggestionTopics> GetSuggestionsAsync([FromServices] ChatSuggestions suggestions, CancellationToken cancellationToken)
    {
        return suggestions.GetTopicsAsync(cancellationToken);
    }

    [HttpGet]
    public Task<List<ChatInfo>> ListAsync([FromQuery] ListWindow window, CancellationToken cancellationToken)
    {
        return history.ListAsync(User.GetAccountId(), window, cancellationToken);
    }

    [HttpPost]
    public async Task<ActionResult<ChatInfo>> CreateAsync(CancellationToken cancellationToken)
    {
        ChatInfo chat = await history.CreateAsync(User.GetAccountId(), cancellationToken);
        return CreatedAtRoute(nameof(GetHistoryAsync), new { id = chat.Id }, chat);
    }

    [HttpGet("{id:guid}/messages", Name = nameof(GetHistoryAsync))]
    public async Task<ActionResult<List<ChatTurn>>> GetHistoryAsync(Guid id, [FromQuery] HistoryQuery query, CancellationToken cancellationToken)
    {
        HistoryWindow window = new(query.Limit, query.Before);
        ChatKey key = new(User.GetAccountId(), id);
        List<ChatTurn>? turns = await history.ReadAsync(key, window, cancellationToken);
        return turns is null ? NotFound() : turns;
    }

    [HttpPost("{id:guid}/messages")]
    [ProducesResponseType(typeof(string), 200, "text/event-stream")]
    public async Task<IActionResult> SendAsync(Guid id, MessageInput input, CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), id);
        Ask message = new(input.Question, input.Mode, input.ReviseFile, input.Choice, input.SelectedTemplateId, input.ExpectedTurnId);
        ChatOutcome outcome = await sendMessage.ExecuteAsync(key, message, this, cancellationToken);
        return Present(outcome, new EmptyResult());
    }

    [HttpDelete("{id:guid}")]
    public async Task<IActionResult> DeleteAsync(Guid id, CancellationToken cancellationToken)
    {
        ChatOutcome outcome = await history.DeleteAsync(User.GetAccountId(), id, cancellationToken);
        return Present(outcome, NoContent());
    }

    void IChatOutput.Start()
    {
        Response.ContentType = "text/event-stream; charset=utf-8";
        Response.Headers.CacheControl = "no-cache, no-store";
    }

    Task IChatOutput.WriteAsync(string text, CancellationToken cancellationToken)
    {
        return EmitAsync(StreamEventType.Token, text, cancellationToken);
    }

    Task IChatOutput.CompleteAsync(ChatInfo chat, CancellationToken cancellationToken)
    {
        return EmitAsync(StreamEventType.Done, "", cancellationToken, chat);
    }

    Task IChatOutput.FailAsync(Exception error, CancellationToken cancellationToken)
    {
        logger.LogWarning(error, "Ошибка ответа в чате {Id}", RouteData.Values["id"]);
        bool showDetails = error is ChatServiceException or DocumentConflictException;
        string message = showDetails ? error.Message : "Не удалось завершить ответ. Попробуйте ещё раз.";
        return EmitAsync(StreamEventType.Error, message, cancellationToken);
    }

    private IActionResult Present(ChatOutcome outcome, IActionResult success)
    {
        return outcome switch
        {
            ChatOutcome.Completed => success,
            ChatOutcome.Busy => Conflict("Дождитесь завершения ответа в этом чате."),
            ChatOutcome.Missing => NotFound(),
            ChatOutcome.StaleChoice => Conflict("Этот вариант больше недоступен. Обновите чат и проверьте последний вопрос."),
            ChatOutcome.RevisionRequired => BadRequest("Укажите документ, который хотите исправить."),
            _ => throw new ArgumentOutOfRangeException(nameof(outcome)),
        };
    }

    private async Task EmitAsync(StreamEventType type, string text, CancellationToken cancellationToken, ChatInfo? chat = null)
    {
        await Response.WriteAsync($"data: {JsonSerializer.Serialize(new { type, text, chat }, EventJson)}\n\n", cancellationToken);
        await Response.Body.FlushAsync(cancellationToken);
    }
}