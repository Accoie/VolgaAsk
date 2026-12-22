using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Api.Controllers.Requests;

public sealed record RecognitionArchiveQuery(
    [Range(0, int.MaxValue)] int Offset = 0,
    [Range(1, 100)] int Limit = 40,
    [StringLength(500)] string? Search = null,
    [Range(-840, 840)] int UtcOffsetMinutes = 0);