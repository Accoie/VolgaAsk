namespace VolgaAsk;

public sealed record ArchivePage(int Offset = 0, int Limit = 40, string? Search = null, int UtcOffsetMinutes = 0);