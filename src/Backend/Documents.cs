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
public record ChatRoute(JsonElement? Draft, string? Answer, string? RagQuery, DocumentStep? Document);
public record ReviewReport(string Report);
public record ReviewFailure(string Detail);
public sealed class ReviewException(string message) : Exception(message);
public record ReviewPermission(bool AllowExternal);

public sealed class Documents(IHttpClientFactory clients)
{
    private const string RoutingResultMissing = "Модуль маршрутизации не вернул результат.";
    private const string ReviewInterrupted = "Проверка прервана.";

    internal static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web)
    {
        Converters =
        {
            new JsonStringEnumConverter<DialogState>(JsonNamingPolicy.SnakeCaseUpper, allowIntegerValues: false),
            new JsonStringEnumConverter(JsonNamingPolicy.CamelCase, allowIntegerValues: false)
        }
    };

    public async Task<ChatRoute> Route(string question, string? draft, ChatMode mode, string? previous, string history,
        ChatChoice? choice, CancellationToken ct)
    {
        var state = draft == null ? (JsonElement?)null : JsonSerializer.Deserialize<JsonElement>(draft);
        var last = previous == null ? (JsonElement?)null : JsonSerializer.Deserialize<JsonElement>(previous);
        using var client = clients.CreateClient("intent-router");
        using var response = await client.PostAsJsonAsync("chat-route",
            new { question, draft = state, mode, previous = last, history, choice }, JsonOptions, ct);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<ChatRoute>(JsonOptions, ct)
            ?? throw new InvalidOperationException(RoutingResultMissing);
    }

    public async Task<string> Review(Guid chatId, Guid fileId, bool external, CancellationToken ct)
    {
        using var client = clients.CreateClient("reviewer");
        using var response = await client.PostAsJsonAsync($"review/{chatId}/{fileId}", new { allow_external = external }, ct);
        if (response.StatusCode == System.Net.HttpStatusCode.UnprocessableEntity)
        {
            var failure = await response.Content.ReadFromJsonAsync<ReviewFailure>(ct);
            throw new ReviewException(failure?.Detail ?? ReviewInterrupted);
        }
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<ReviewReport>(ct))!.Report;
    }

    public static string Folder(Guid chatId) => Path.Combine("/storage", chatId.ToString());
    public static string PathFor(Guid chatId, Guid fileId) => Path.Combine(Folder(chatId), $"{fileId}.docx");

    public static async Task Save(Guid chatId, Guid fileId, byte[] data, CancellationToken ct)
    {
        Directory.CreateDirectory(Folder(chatId));
        await File.WriteAllBytesAsync(PathFor(chatId, fileId), data, ct);
    }
}
