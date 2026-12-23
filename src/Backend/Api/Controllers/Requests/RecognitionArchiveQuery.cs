using System.ComponentModel.DataAnnotations;

using VolgaAsk.Application.Contracts;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record RecognitionArchiveQuery(
    [Range(0, int.MaxValue)] int Offset = 0,
    [Range(1, PaginationOptions.MaximumLimit)] int Limit = PaginationOptions.HistoryLimit,
    [StringLength(RecognitionArchiveQuery.MaxSearchLength)] string? Search = null,
    [Range(-RecognitionArchiveQuery.MaxUtcOffsetMinutes, RecognitionArchiveQuery.MaxUtcOffsetMinutes)] int UtcOffsetMinutes = 0)
{
    internal const int MaxSearchLength = 500;
    internal const int MaxUtcOffsetMinutes = 14 * 60;
}