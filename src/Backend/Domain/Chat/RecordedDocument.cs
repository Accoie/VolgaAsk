namespace VolgaAsk;

public sealed record RecordedDocument(Guid? FileId, bool AwaitingConfirmation, string? Title, DocumentSession? Revision);