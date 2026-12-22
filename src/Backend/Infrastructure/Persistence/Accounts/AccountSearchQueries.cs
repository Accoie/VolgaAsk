using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

internal static class AccountSearchQueries
{
    internal static async Task<AccountPage> SearchAccountsAsync(
        this ApplicationDbContext db,
        AccountSearchCriteria search,
        CancellationToken cancellationToken)
    {
        IQueryable<AccountSummaryRow> matches = db.QueryStudentAccounts().Concat(db.QueryEmployeeAccounts()).ApplyFilters(search);
        Dictionary<Role, int> counts = await matches.CountByRoleAsync(cancellationToken);
        int total = counts.Values.Sum();
        int matched = total;
        if (search.Role is Role role)
        {
            matches = matches.Where(row => row.Role == role);
            matched = counts.GetValueOrDefault(role);
        }

        int pageCount = Math.Max(1, (int)Math.Ceiling((double)matched / search.PageSize));
        int page = Math.Min(search.Page, pageCount);
        List<AccountSummary> items = await matches.OrderBy(row => row.Login).ThenBy(row => row.Id)
            .Skip((page - 1) * search.PageSize).Take(search.PageSize)
            .SelectSummaries().ToListAsync(cancellationToken);

        return new AccountPage(
            items,
            total,
            page,
            pageCount,
            counts.GetValueOrDefault(Role.Student),
            counts.GetValueOrDefault(Role.Employee),
            counts.GetValueOrDefault(Role.Admin));
    }

    private static Task<Dictionary<Role, int>> CountByRoleAsync(
        this IQueryable<AccountSummaryRow> matches,
        CancellationToken cancellationToken)
    {
        return matches.GroupBy(row => row.Role)
            .Select(group => new { Role = group.Key, Count = group.Count() })
            .ToDictionaryAsync(group => group.Role, group => group.Count, cancellationToken);
    }

    private static IQueryable<AccountSummaryRow> ApplyFilters(this IQueryable<AccountSummaryRow> accounts, AccountSearchCriteria search)
    {
        if (search.IsActive is bool isActive)
        {
            accounts = accounts.Where(row => row.IsActive == isActive);
        }

        if (string.IsNullOrWhiteSpace(search.Search))
        {
            return accounts;
        }

        string pattern = SearchPatternBuilder.BuildContainsPattern(search.Search);
        return accounts.Where(row => EF.Functions.ILike(row.Login, pattern, SearchPatternBuilder.Escape)
            || EF.Functions.ILike(row.FirstName, pattern, SearchPatternBuilder.Escape)
            || EF.Functions.ILike(row.LastName!, pattern, SearchPatternBuilder.Escape));
    }
}