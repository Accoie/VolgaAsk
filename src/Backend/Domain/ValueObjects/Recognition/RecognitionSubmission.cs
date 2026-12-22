using VolgaAsk.Domain.Entities;

namespace VolgaAsk.Domain.ValueObjects.Recognition;

public sealed record RecognitionSubmission(Guid Owner, Guid Id, RecognitionFields Fields, OriginalFile? Source);