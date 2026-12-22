namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognitionSearchCriteria(int Offset = 0, int Limit = 40, string? Search = null, int UtcOffsetMinutes = 0);