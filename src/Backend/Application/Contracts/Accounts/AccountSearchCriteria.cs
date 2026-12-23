using System.ComponentModel.DataAnnotations;

using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Accounts;

public sealed class AccountSearchCriteria
{
    private const int MaxPage = 1_000_000;
    private const int MaxSearchLength = 200;

    [Range(1, MaxPage)]
    public int Page { get; init; } = 1;

    [Range(1, PaginationOptions.MaximumLimit)]
    public int PageSize { get; init; } = 20;

    [MaxLength(MaxSearchLength)]
    public string? Search { get; init; }

    public Role? Role { get; init; }

    public bool? IsActive { get; init; }
}