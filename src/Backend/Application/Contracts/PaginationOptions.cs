using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Application.Contracts;

public class PaginationOptions
{
    public const int MaximumLimit = 100;
    public const int HistoryLimit = 40;
    private const int DefaultLimit = 30;
    private const int MaxSearchLength = 256;

    [Range(0, int.MaxValue)]
    public int Offset { get; init; }

    [Range(1, MaximumLimit)]
    public int Limit { get; init; } = DefaultLimit;

    [MaxLength(MaxSearchLength)]
    public string? Search { get; init; }
}