namespace VolgaAsk;

public sealed record RecognitionSubmission(Guid Owner, Guid Id, RecognitionFields Fields, OriginalFile? Source);