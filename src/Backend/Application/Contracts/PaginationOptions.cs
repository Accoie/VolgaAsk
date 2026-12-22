using System.ComponentModel.DataAnnotations;

namespace VolgaAsk.Application.Contracts;

public class PaginationOptions
{
    private const int DefaultLimit = 30;
    private const int MaximumLimit = 100;

    [Range(0, int.MaxValue)]
    public int Offset { get; init; }

    [Range(1, MaximumLimit)]
    public int Limit { get; init; } = DefaultLimit;

    [MaxLength(256)]
    public string? Search { get; init; }
}