namespace VolgaAsk.Domain.ValueObjects.Chats;

public record AnswerSource(string DocumentId, int ChunkId, int[] Pages, string Title, string? Version);