using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

internal sealed class AccountSummaryRow
{
    public required Guid Id { get; init; }

    public required string Login { get; init; }

    public required string FirstName { get; init; }

    public string? LastName { get; init; }

    public required bool IsActive { get; init; }

    public required int SessionVersion { get; init; }

    public required Role Role { get; init; }
}