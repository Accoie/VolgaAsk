namespace VolgaAsk;

public sealed record AccountPage(
    IReadOnlyList<AccountInfo> Items,
    int Total,
    int Page,
    int PageCount,
    int Students,
    int Employees,
    int Administrators);