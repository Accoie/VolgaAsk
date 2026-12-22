using System.ComponentModel.DataAnnotations;

using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Application.Contracts.Accounts;

public sealed class AccountSearchCriteria
{
    [Range(1, 1000000)]
    public int Page { get; init; } = 1;

    [Range(1, 100)]
    public int PageSize { get; init; } = 20;

    [MaxLength(200)]
    public string? Search { get; init; }

    public Role? Role { get; init; }

    public bool? IsActive { get; init; }
}