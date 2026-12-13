using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace VolgaAsk;

public record GeneratedFile(string Title, byte[] Content);
public enum DialogState
{
    AwaitingDocument,
    AwaitingTemplateConfirmation,
    CollectingData,
    AwaitingGenerationConfirmation,
    Generated,
    Cancelled
}
public record DocumentStep(string Answer, JsonElement Session, DialogState State, GeneratedFile? File);
internal enum DocumentMode { Start, Continue, Revise }

public sealed class Documents(IHttpClientFactory clients)
{
    internal static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web)
    {
        Converters =
        {
            new JsonStringEnumConverter<DialogState>(JsonNamingPolicy.SnakeCaseUpper, allowIntegerValues: false),
            new JsonStringEnumConverter(JsonNamingPolicy.CamelCase, allowIntegerValues: false)
        }
    };

    internal async Task<DocumentStep> ProcessMessage(string question, JsonElement? session, DocumentMode mode,
        CancellationToken ct)
    {
        using var client = clients.CreateClient("generator");
        using var response = await client.PostAsJsonAsync("message", new { question, session, mode }, JsonOptions, ct);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<DocumentStep>(JsonOptions, ct)
            ?? throw new InvalidOperationException("Генератор документов не вернул результат.");
    }

    public static string Folder(Guid chatId) => Path.Combine("/storage", chatId.ToString());
    public static string PathFor(Guid chatId, Guid fileId) => Path.Combine(Folder(chatId), $"{fileId}.docx");

    public static async Task Save(Guid chatId, Guid fileId, byte[] data, CancellationToken ct)
    {
        Directory.CreateDirectory(Folder(chatId));
        await File.WriteAllBytesAsync(PathFor(chatId, fileId), data, ct);
    }
}
