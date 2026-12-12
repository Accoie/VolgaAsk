using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.RateLimiting;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

[ApiController, Route("api/chats")]
public sealed class ChatsController(AppDb db, RagClient rag, Documents documents, ILogger<ChatsController> logger) : ControllerBase
{
    private const string AnswerFailed = "Не удалось завершить ответ. Попробуйте ещё раз.";
    private const string RevisionDocumentRequired = "Укажите документ, который хотите исправить.";
    private const string ChatAnswerInProgress = "Дождитесь завершения ответа в этом чате.";
    private const string EmptyRagAnswer = "RAG вернул пустой ответ.";
    private const string RoutingQuestionAlreadyResolved = "Уточнение уже завершено.";

    private IQueryable<Chat> Owned => db.Chats.Where(x => x.OwnerId == User.AccountId());

    [AllowAnonymous, EnableRateLimiting("guest-chat"), HttpPost("guest/messages")]
    [RequestSizeLimit(65536), Produces("text/event-stream"), ProducesResponseType(typeof(string), 200)]
    public async Task<IActionResult> AskAsGuest(GuestQuestion input, CancellationToken ct)
    {
        PrepareStream();
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(TimeSpan.FromMinutes(10));
        try
        {
            await StreamAnswer(input.Question.Trim(), "", timeout.Token);
            await Emit("done", "", ct);
        }
        catch (Exception ex) when (!ct.IsCancellationRequested)
        {
            logger.LogWarning(ex, "Ошибка справочного ответа для гостя");
            await Emit("error", ex is RagException ? ex.Message : AnswerFailed, ct);
        }
        return new EmptyResult();
    }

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
        var awaitingIntent = AwaitingIntent(chat.Draft);
        return turns.Select((t, i) => new ChatTurn(t.Id, t.ChatId, t.Question, t.Answer, t.FileId,
            t.DocumentTitle, t.Report, t.AwaitingConfirmation, awaitingIntent && i == turns.Count - 1)).ToList();
    }

    private static bool AwaitingIntent(string? draft)
    {
        if (draft is null) return false;
        using var session = JsonDocument.Parse(draft);
        return session.RootElement.ValueKind == JsonValueKind.Object &&
            session.RootElement.TryGetProperty("routing_question", out var query) &&
            query.ValueKind == JsonValueKind.String && !string.IsNullOrWhiteSpace(query.GetString());
    }

    [HttpPost("{id:guid}/messages"), Produces("text/event-stream")]
    [ProducesResponseType(typeof(string), 200)]
    public async Task<IActionResult> Send(Guid id, Ask input, CancellationToken ct)
    {
        if (input.Mode == ChatMode.Revise && !input.ReviseFile.HasValue)
            return BadRequest(RevisionDocumentRequired);
        await using var transaction = await db.Database.BeginTransactionAsync(ct);
        if (!await TryLockChat(id, ct))
            return Conflict();
        var chat = await Owned.SingleOrDefaultAsync(x => x.Id == id, ct);
        if (chat is null)
            return NotFound();

        await db.Entry(chat).Collection(x => x.Turns).Query().OrderByDescending(x => x.Id).Take(4).LoadAsync(ct);
        var question = input.Question.Trim();
        var draft = chat.Draft;
        var awaitingIntent = AwaitingIntent(draft);
        if (input.Choice != null && (!awaitingIntent || input.ReviseFile.HasValue))
            return new ContentResult { StatusCode = StatusCodes.Status409Conflict, ContentType = "text/plain; charset=utf-8",
                Content = RoutingQuestionAlreadyResolved };
        if (input.ReviseFile.HasValue)
        {
            var saved = await db.Turns.Where(t => t.ChatId == id && t.FileId == input.ReviseFile)
                .Select(t => t.Revision).SingleOrDefaultAsync(ct);
            if (saved == null) return NotFound();
            draft = saved;
            input = input with { Mode = ChatMode.Revise };
        }
        PrepareStream();
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(TimeSpan.FromMinutes(10));
        Guid? fileId = null;
        var committed = false;
        try
        {
            var previous = input.Mode == ChatMode.Auto && !awaitingIntent
                ? await db.Turns.Where(t => t.ChatId == id && t.FileId != null).OrderByDescending(t => t.Id)
                    .Select(t => t.Revision).FirstOrDefaultAsync(ct) : null;
            var route = await documents.Route(question, draft, input.Mode, previous, chat.RecentHistory(), input.Choice, timeout.Token);
            var step = route.Document;
            var answer = route.RagQuery is { } query ? await StreamAnswer(query, chat.RecentHistory(), timeout.Token) : route.Answer!;
            if (step?.State == DialogState.AwaitingGenerationConfirmation)
                answer += "\n\nПосле подтверждения обезличенная копия пройдёт проверку в GigaChat.";
            if (step?.File is { } file)
            {
                fileId = Guid.NewGuid();
                await Documents.Save(id, fileId.Value, file.Content, ct);
            }
            var turn = chat.Complete(question, answer, route.Draft?.GetRawText(), step, fileId);
            if (fileId is { } generatedFileId)
                db.ReviewOutbox.Add(new ReviewOutboxMessage { Turn = turn, ChatId = id, FileId = generatedFileId });
            await db.SaveChangesAsync(ct);
            await transaction.CommitAsync(ct);
            committed = true;
            if (route.RagQuery == null)
                await Emit("token", answer, ct);
            await Emit("done", "", ct);
        }
        catch (Exception ex) when (!ct.IsCancellationRequested)
        {
            logger.LogWarning(ex, "Ошибка ответа в чате {Id}", id);
            await Emit("error", ex is RagException ? ex.Message : AnswerFailed, ct);
        }
        finally
        {
            if (!committed && fileId.HasValue) System.IO.File.Delete(Documents.PathFor(id, fileId.Value));
        }
        return new EmptyResult();
    }

    [HttpDelete("{id:guid}")]
    public async Task<IActionResult> Delete(Guid id, CancellationToken ct)
    {
        await using var transaction = await db.Database.BeginTransactionAsync(ct);
        var chat = Owned.Where(x => x.Id == id);
        if (!await chat.AnyAsync(ct))
            return NotFound();
        if (!await TryLockChat(id, ct))
            return Conflict(ChatAnswerInProgress);
        var deleted = await chat.ExecuteDeleteAsync(ct);
        await transaction.CommitAsync(ct);
        if (deleted > 0 && Directory.Exists(Documents.Folder(id)))
            Directory.Delete(Documents.Folder(id), true);
        return deleted == 0 ? NotFound() : NoContent();
    }

    private Task<bool> TryLockChat(Guid id, CancellationToken ct) =>
        db.Database.SqlQuery<bool>(
            $"SELECT pg_try_advisory_xact_lock(hashtextextended({id.ToString()}, 0)) AS \"Value\"").SingleAsync(ct);

    private void PrepareStream()
    {
        Response.ContentType = "text/event-stream; charset=utf-8";
        Response.Headers.CacheControl = "no-cache, no-store";
    }

    private async Task<string> StreamAnswer(string question, string history, CancellationToken ct)
    {
        var answer = new StringBuilder();
        await foreach (var item in rag.Answer(question, history, ct))
        {
            answer.Append(item.Text);
            await Emit("token", item.Text, ct);
        }
        if (answer.Length == 0)
            throw new InvalidDataException(EmptyRagAnswer);
        return answer.ToString();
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
