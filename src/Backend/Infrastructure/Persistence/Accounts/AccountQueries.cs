using Microsoft.EntityFrameworkCore;

using VolgaAsk.Infrastructure.Persistence.University;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

/// <summary>Выбирает профиль текущей роли, сохраняя второй профиль при смене роли.</summary>
internal static class AccountQueries
{
    internal static IQueryable<Guid> QueryActiveAdministratorIds(this ApplicationDbContext db)
    {
        IQueryable<Guid> admins = db.QueryAdministratorIds();
        return db.Accounts.Where(account => account.IsActive && account.Type == AccountType.Employee && admins.Contains(account.Id))
            .Select(account => account.Id);
    }

    internal static Task<AccountInfo> GetSummaryAsync(this ApplicationDbContext db, Account account, CancellationToken cancellationToken)
    {
        return db.QueryAccounts(account.Type).Where(row => row.Id == account.Id).SelectSummaries().SingleAsync(cancellationToken);
    }

    internal static IQueryable<AccountRow> QueryAccounts(this ApplicationDbContext db, AccountType type)
    {
        return type switch
        {
            AccountType.Student => db.QueryStudentAccounts(),
            AccountType.Employee => db.QueryEmployeeAccounts(),
            _ => throw new ArgumentOutOfRangeException(nameof(type)),
        };
    }

    internal static IQueryable<AccountRow> QueryStudentAccounts(this ApplicationDbContext db)
    {
        return from account in db.Accounts
               join student in db.Set<StudentRow>() on account.Id equals student.AccountId
               where account.Type == AccountType.Student
               select new AccountRow
               {
                   Id = account.Id,
                   Login = account.Login,
                   FirstName = student.FirstName,
                   LastName = student.LastName,
                   IsActive = account.IsActive,
                   SessionVersion = account.SessionVersion,
                   Role = Role.Student,
               };
    }

    internal static IQueryable<AccountRow> QueryEmployeeAccounts(this ApplicationDbContext db)
    {
        return from account in db.Accounts
               join employee in db.Set<EmployeeRow>() on account.Id equals employee.AccountId
               where account.Type == AccountType.Employee
               let admin = db.Set<AdministratorRow>().Any(grant => grant.EmployeeId == employee.EmployeeId)
               select new AccountRow
               {
                   Id = account.Id,
                   Login = account.Login,
                   FirstName = employee.FirstName ?? "",
                   LastName = employee.LastName,
                   IsActive = account.IsActive,
                   SessionVersion = account.SessionVersion,
                   Role = admin ? Role.Admin : Role.Employee,
               };
    }

    internal static IQueryable<AccountInfo> SelectSummaries(this IQueryable<AccountRow> accounts)
    {
        return accounts.Select(row => new AccountInfo(
            row.Id,
            row.Login,
            row.FirstName,
            row.Role,
            row.IsActive,
            FormatInitials(row.FirstName, row.LastName)));
    }

    private static IQueryable<Guid> QueryAdministratorIds(this ApplicationDbContext db)
    {
        return from employee in db.Set<EmployeeRow>()
               join grant in db.Set<AdministratorRow>() on employee.EmployeeId equals grant.EmployeeId
               select employee.AccountId;
    }

    private static string FormatInitials(string first, string? last)
    {
        return string.Concat(first.Take(1).Concat((last ?? "").Take(1)));
    }
}