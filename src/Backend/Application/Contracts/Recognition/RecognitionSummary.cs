namespace VolgaAsk;

public sealed record RecognitionSummary(Guid Id, string Title, DateTimeOffset CreatedAt, string? Applicant);