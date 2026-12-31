using System.Net.Mime;

using Microsoft.AspNetCore.Mvc;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Controllers.Requests;
using VolgaAsk.Api.Streaming;
using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.UseCases.Chats;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects.Chats;

namespace VolgaAsk.Api.Controllers;

[ApiController]
[Route("api/chats")]
public sealed class ChatsController(ILogger<ChatResponseStream> logger) : ControllerBase
{
    private const string ChatBusy = "Дождитесь завершения ответа в этом чате.";
    private const string StaleChoice = "Этот вариант больше недоступен. Обновите чат и проверьте последний вопрос.";
    private const string RevisionRequired = "Укажите документ, который хотите исправить.";

    [HttpGet("templates")]
    public Task<List<ChatOption>> ListTemplatesAsync(
        [FromServices] ListChatTemplatesUseCase catalog,
        CancellationToken cancellationToken)
    {
        return catalog.ExecuteAsync(cancellationToken);
    }

    [HttpGet("suggestions")]
    public Task<SuggestionTopics> GetChatSuggestionsAsync(
        [FromServices] GetChatSuggestionsUseCase suggestions,
        CancellationToken cancellationToken)
    {
        return suggestions.ExecuteAsync(cancellationToken);
    }

    [HttpGet]
    public Task<List<ChatSummary>> ListChatsAsync(
        [FromServices] ListChatsUseCase listChats,
        [FromQuery] PaginationOptions window,
        CancellationToken cancellationToken)
    {
        return listChats.ExecuteAsync(User.GetAccountId(), window, cancellationToken);
    }

    [HttpPost]
    public async Task<ActionResult<ChatSummary>> CreateChatAsync(
        [FromServices] CreateChatUseCase createChat,
        CancellationToken cancellationToken)
    {
        ChatSummary chat = await createChat.ExecuteAsync(User.GetAccountId(), cancellationToken);
        return CreatedAtRoute(nameof(GetChatHistoryAsync), new { id = chat.Id }, chat);
    }

    [HttpGet("{id:guid}/messages", Name = nameof(GetChatHistoryAsync))]
    public async Task<ActionResult<List<ChatTurnResponse>>> GetChatHistoryAsync(
        [FromServices] GetChatHistoryUseCase getChatHistory,
        Guid id,
        [FromQuery] ChatHistoryQuery query,
        CancellationToken cancellationToken)
    {
        ChatHistoryWindow window = new(query.Limit, query.Before);
        ChatKey key = new(User.GetAccountId(), id);
        List<ChatTurnResponse>? turns = await getChatHistory.ExecuteAsync(key, window, cancellationToken);
        return turns is null ? NotFound() : turns;
    }

    [HttpPost("{id:guid}/messages")]
    [ProducesResponseType(typeof(string), StatusCodes.Status200OK, MediaTypeNames.Text.EventStream)]
    public async Task<IActionResult> SendMessageAsync(
        [FromServices] SendMessageUseCase sendMessage,
        Guid id,
        SendMessageRequest request,
        CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), id);
        SendMessageCommand command = new(
            request.Question,
            request.Mode,
            request.ReviseFile,
            request.Choice,
            request.SelectedTemplateId,
            request.ExpectedTurnId,
            User.GetAccountRole());
        ChatResponseStream responseStream = new(Response, id, logger);
        ChatOperationResult outcome = await sendMessage.ExecuteAsync(key, command, responseStream, cancellationToken);
        return CreateChatResponse(outcome, new EmptyResult());
    }

    [HttpDelete("{id:guid}")]
    public async Task<IActionResult> DeleteChatAsync(
        [FromServices] DeleteChatUseCase deleteChat,
        Guid id,
        CancellationToken cancellationToken)
    {
        ChatKey key = new(User.GetAccountId(), id);
        ChatOperationResult outcome = await deleteChat.ExecuteAsync(key, cancellationToken);
        return CreateChatResponse(outcome, NoContent());
    }

    private IActionResult CreateChatResponse(ChatOperationResult outcome, IActionResult success)
    {
        return outcome switch
        {
            ChatOperationResult.Completed => success,
            ChatOperationResult.Busy => Conflict(ChatBusy),
            ChatOperationResult.Missing => NotFound(),
            ChatOperationResult.StaleChoice => Conflict(StaleChoice),
            ChatOperationResult.RevisionRequired => BadRequest(RevisionRequired),
            _ => throw new ArgumentOutOfRangeException(nameof(outcome)),
        };
    }
}