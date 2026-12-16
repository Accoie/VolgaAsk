using Microsoft.EntityFrameworkCore;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace VolgaAsk;

public record GeneratedFile(string Title, byte[] Content);
public enum DialogState
{
    AwaitingDocument,
    CollectingData,
    AwaitingGenerationConfirmation,
    Generated,
    Cancelled
}
public record DocumentStep(string Answer, JsonElement Session, DialogState State, GeneratedFile? File, string[]? RequestedKeys = null);
internal enum DocumentMode { Start, Continue, Revise, Select, Confirm }

public sealed class Documents(IHttpClientFactory clients, AppDb db, IHttpContextAccessor http)
{
    internal static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web)
    {
        Converters =
        {
            new JsonStringEnumConverter<QuestionKind>(JsonNamingPolicy.SnakeCaseLower, allowIntegerValues: false),
            new JsonStringEnumConverter<DialogState>(JsonNamingPolicy.SnakeCaseUpper, allowIntegerValues: false),
            new JsonStringEnumConverter(JsonNamingPolicy.CamelCase, allowIntegerValues: false)
        }
    };

    internal async Task<DocumentStep> ProcessMessage(string question, JsonElement? session, DocumentMode mode,
        CancellationToken ct)
    {
        using var client = clients.CreateClient("generator");
        var step = await Send(client, new { question, session, mode }, ct);
        if (step.RequestedKeys is not { } keys) return step;

        var profile = await LoadProfile(keys, ct);
        return await Send(client, new { question, step.Session, mode = DocumentMode.Continue, profile }, ct);
    }

    private static async Task<DocumentStep> Send(HttpClient client, object payload, CancellationToken ct)
    {
        using var response = await client.PostAsJsonAsync("message", payload, JsonOptions, ct);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<DocumentStep>(JsonOptions, ct)
            ?? throw new InvalidOperationException("Генератор документов не вернул результат.");
    }

    private async Task<JsonElement> LoadProfile(string[] keys, CancellationToken ct)
    {
        if (keys.Length == 0) return JsonSerializer.Deserialize<JsonElement>("{}");
        var owner = http.HttpContext!.User.AccountId();
        var profile = await db.Database.SqlQuery<string>($"""
            SELECT coalesce(jsonb_object_agg(f.key, f.value), jsonb_build_object())::text AS "Value"
            FROM university.document_profile p
            CROSS JOIN LATERAL jsonb_each(jsonb_strip_nulls(to_jsonb(p) - 'account_id')) f
            WHERE p.account_id = {owner} AND f.key = ANY({keys})
            """).SingleAsync(ct);
        return JsonSerializer.Deserialize<JsonElement>(profile);
    }

    public static string Folder(Guid chatId) => Path.Combine("/storage", chatId.ToString());
    public static string PathFor(Guid chatId, Guid fileId) => Path.Combine(Folder(chatId), $"{fileId}.docx");

    public static async Task Save(Guid chatId, Guid fileId, byte[] data, CancellationToken ct)
    {
        Directory.CreateDirectory(Folder(chatId));
        await File.WriteAllBytesAsync(PathFor(chatId, fileId), data, ct);
    }
}
