namespace VolgaAsk.Application.Contracts.Accounts;

public sealed record AccountPage(
    IReadOnlyList<AccountSummary> Items,
    int Total,
    int Page,
    int PageCount,
    int Students,
    int Employees,
    int Administrators);