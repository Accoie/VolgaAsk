using System.Text;
using System.Text.Json;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

/// <summary>Ведёт один шаг диалога и сохраняет ответ вместе с заданием проверки файла.</summary>
public sealed class ChatGeneration(AppDb db, ChatRouting routing, RagClient rag)
{
    internal async Task Generate(Chat chat, Ask input, ChatDraft draft,
        Func<string, CancellationToken, Task> emit, CancellationToken ct)
    {
        var previous = input.Mode == ChatMode.Auto && draft.RoutingQuestion.Length == 0
            ? await db.Turns.Where(t => t.ChatId == chat.Id && t.FileId != null).OrderByDescending(t => t.Id)
                .Select(t => t.Revision).FirstOrDefaultAsync(ct) : null;
        var topic = Conversation.Latest(chat.RecentHistory());
        var question = input.Question.Trim();
        var route = await routing.Route(question, draft, input.Mode, previous, topic.Entries, input.Choice, ct);
        var context = topic.For(route.Question?.Kind);
        var parent = chat.Turns.SingleOrDefault(t => t.Id == context.ParentId);
        var reply = await ResolveReply(route, parent, context.Entries, emit, ct);
        await Persist(chat, question, route, reply, context.ParentId, ct);
        if (route.Question is null) await emit(reply.Text, ct);
    }

    private async Task Persist(Chat chat, string question, ChatRoute route, ChatReply reply, long? parent, CancellationToken ct)
    {
        var step = route.Document;
        Guid? fileId = step?.File == null ? null : Guid.NewGuid();
        try
        {
            if (fileId is Guid id) await Documents.Save(chat.Id, id, step!.File!.Content, ct);
            var turn = chat.Complete(question, reply.Text, route.Draft.Save(), step, fileId, reply.Sources,
                route.Question?.Kind, parent);
            if (fileId is Guid generated)
                db.ReviewOutbox.Add(new ReviewOutboxMessage { Turn = turn, ChatId = chat.Id, FileId = generated });
            await db.SaveChangesAsync(ct);
        }
        catch
        {
            if (fileId.HasValue) System.IO.File.Delete(Documents.PathFor(chat.Id, fileId.Value));
            throw;
        }
    }

    private async Task<ChatReply> ResolveReply(ChatRoute route, Turn? previous, HistoryEntry[] history,
        Func<string, CancellationToken, Task> emit, CancellationToken ct)
    {
        if (route.Question is not { } plan)
            return new(route.Answer!);
        var reuse = plan.Kind is QuestionKind.Explanation or QuestionKind.SourceRequest;
        var references = reuse ? SourceProjection.ReadSources(previous?.Sources) : [];

        var answer = new StringBuilder();
        string? sources = null;
        await foreach (var item in rag.Answer(plan, history, references, ct))
        {
            if (item.Type == "done")
            {
                if (item.Sources is { Length: > 0 })
                    sources = JsonSerializer.Serialize(item.Sources);
                break;
            }
            answer.Append(item.Text);
            await emit(item.Text, ct);
        }
        var text = answer.ToString();
        if (string.IsNullOrWhiteSpace(text))
            throw new InvalidDataException("RAG вернул пустой ответ.");
        return new(text, reuse ? previous?.Sources : sources);
    }
}
