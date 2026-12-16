using System.Text.Json;
using Microsoft.AspNetCore.Mvc;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

[ApiController, Route("api/chats")]
public sealed class ChatsController(AppDb db, ChatGeneration generation, ILogger<ChatsController> logger) : ControllerBase
{
    private const string AnswerFailed = "Не удалось завершить ответ. Попробуйте ещё раз.";
    private const string RevisionDocumentRequired = "Укажите документ, который хотите исправить.";
    private const string ChatAnswerInProgress = "Дождитесь завершения ответа в этом чате.";
    private const string RoutingQuestionAlreadyResolved = "Уточнение уже завершено.";

    private IQueryable<Chat> Owned => db.Chats.Where(x => x.OwnerId == User.AccountId());

    [HttpGet]
    public Task<List<ChatInfo>> List(CancellationToken ct) => Owned.OrderByDescending(x => x.UpdatedAt)
        .Select(x => new ChatInfo(x.Id, x.Title, x.UpdatedAt)).ToListAsync(ct);

    [HttpPost]
    public async Task<ActionResult<ChatInfo>> Create(CancellationToken ct)
    {
        var chat = Chat.Start(User.AccountId());
        db.Chats.Add(chat);
        await db.SaveChangesAsync(ct);
        return CreatedAtAction(nameof(History), new { id = chat.Id }, new ChatInfo(chat.Id, chat.Title, chat.UpdatedAt));
    }

    [HttpGet("{id:guid}/messages")]
    public async Task<ActionResult<List<ChatTurn>>> History(Guid id, CancellationToken ct)
    {
        var chat = await Owned.Where(x => x.Id == id).Select(x => new { x.Draft }).SingleOrDefaultAsync(ct);
        if (chat is null)
            return NotFound();
        var turns = await db.Turns.Where(x => x.ChatId == id).OrderBy(x => x.Id).ToListAsync(ct);
        var draft = ChatDraft.Load(chat.Draft);
        var awaitingIntent = draft.RoutingQuestion.Length > 0;
        return turns.Select((t, i) => new ChatTurn(t.Id, t.ChatId, t.Question, t.Answer, t.FileId,
            t.DocumentTitle, t.Report, t.AwaitingConfirmation, awaitingIntent && i == turns.Count - 1,
            i == turns.Count - 1 ? draft.Options : [], SourceProjection.ReadSources(t.Sources))).ToList();
    }

    [HttpPost("{id:guid}/messages")]
    [ProducesResponseType(typeof(string), 200, "text/event-stream")]
    public async Task<IActionResult> Send(Guid id, Ask input, CancellationToken ct)
    {
        if (input.Mode == ChatMode.Revise && !input.ReviseFile.HasValue)
            return BadRequest(RevisionDocumentRequired);
        var token = Guid.NewGuid();
        var expiresAt = DateTime.UtcNow + LeaseDuration;
        var acquired = await Available(id).ExecuteUpdateAsync(set => set
            .SetProperty(x => x.ProcessingToken, token)
            .SetProperty(x => x.ProcessingUntil, expiresAt), ct);
        if (acquired == 0) return await BusyOrMissing(id, ct);

        try
        {
            var chat = await Owned.SingleAsync(x => x.Id == id && x.ProcessingToken == token, ct);
            return await HandleMessage(chat, input, ct);
        }
        finally
        {
            await Owned.Where(x => x.Id == id && x.ProcessingToken == token)
                .ExecuteUpdateAsync(set => set.SetProperty(x => x.ProcessingToken, (Guid?)null)
                    .SetProperty(x => x.ProcessingUntil, (DateTime?)null), CancellationToken.None);
        }
    }

    private static readonly TimeSpan AnswerTimeout = TimeSpan.FromMinutes(10);
    private static readonly TimeSpan LeaseDuration = AnswerTimeout + TimeSpan.FromMinutes(1);

    private IQueryable<Chat> Available(Guid id) => Owned.Where(x => x.Id == id &&
        (x.ProcessingToken == null || x.ProcessingUntil < DateTime.UtcNow));

    private async Task<IActionResult> BusyOrMissing(Guid id, CancellationToken ct) =>
        await Owned.AnyAsync(x => x.Id == id, ct) ? Conflict(ChatAnswerInProgress) : NotFound();

    private async Task<IActionResult> HandleMessage(Chat chat, Ask input, CancellationToken ct)
    {
        var draft = ChatDraft.Load(chat.Draft);
        if (!ValidAction(input, draft)) return Conflict(RoutingQuestionAlreadyResolved);
        if (input.ReviseFile.HasValue)
        {
            var saved = await db.Turns.Where(t => t.ChatId == chat.Id && t.FileId == input.ReviseFile)
                .Select(t => t.Revision).SingleOrDefaultAsync(ct);
            if (saved == null) return NotFound();
            draft = ChatDraft.Load(saved);
            input = input with { Mode = ChatMode.Revise };
        }
        await db.Entry(chat).Collection(x => x.Turns).Query().OrderByDescending(x => x.Id)
            .Take(Chat.HistoryLimit).LoadAsync(ct);
        PrepareStream();
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(AnswerTimeout);
        try
        {
            await generation.Generate(chat, input, draft, (text, token) => Emit("token", text, token), timeout.Token);
            await Emit("done", "", ct);
        }
        catch (Exception ex) when (!ct.IsCancellationRequested)
        {
            logger.LogWarning(ex, "Ошибка ответа в чате {Id}", chat.Id);
            await Emit("error", ex is RagException ? ex.Message : AnswerFailed, ct);
        }
        return new EmptyResult();
    }

    private static bool ValidAction(Ask input, ChatDraft draft)
    {
        if (input.Mode is ChatMode.Select or ChatMode.Confirm)
            return draft.Document != null && !draft.Paused && draft.RoutingQuestion.Length == 0 &&
                input.Choice == null && input.ReviseFile == null;
        return input.Choice == null || (draft.RoutingQuestion.Length > 0 && !input.ReviseFile.HasValue);
    }

    [HttpDelete("{id:guid}")]
    public async Task<IActionResult> Delete(Guid id, CancellationToken ct)
    {
        if (await Available(id).ExecuteDeleteAsync(ct) == 0) return await BusyOrMissing(id, ct);
        if (Directory.Exists(Documents.Folder(id))) Directory.Delete(Documents.Folder(id), true);
        return NoContent();
    }

    private void PrepareStream()
    {
        Response.ContentType = "text/event-stream; charset=utf-8";
        Response.Headers.CacheControl = "no-cache, no-store";
    }

    private async Task Emit(string type, string text, CancellationToken ct)
    {
        await Response.WriteAsync($"data: {JsonSerializer.Serialize(new { type, text }, EventJson)}\n\n", ct);
        await Response.Body.FlushAsync(ct);
    }

    private static readonly JsonSerializerOptions EventJson = new()
    {
        Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping
    };
}
