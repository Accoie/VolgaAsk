using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed partial class AppDb
{
    internal IQueryable<Guid> AdminIds => Database.SqlQuery<Guid>($"""
        SELECT e.account_id AS "Value" FROM university.administrator
        JOIN university.employee e USING (employee_id)
        JOIN "Accounts" a ON a."Id" = e.account_id
        WHERE a."RoleId" = {(short)AccountType.Employee}
        """);

    internal Task<Role> EffectiveRole(Account account, CancellationToken ct) =>
        AccountSummaries(account.Id).Select(summary => summary.Role).SingleAsync(ct);

    /// <summary>Сохраняет профиль сотрудника при отзыве административных прав.</summary>
    internal async Task SetProfile(Account account, Role role, string name, CancellationToken ct)
    {
        await EnsureProfile(account, name.Trim(), ct);

        if (role == Role.Admin)
            await Database.ExecuteSqlAsync($"""
                INSERT INTO university.administrator (employee_id)
                SELECT employee_id FROM university.employee WHERE account_id = {account.Id}
                ON CONFLICT DO NOTHING
                """, ct);
        else
            await Database.ExecuteSqlAsync($"""
                DELETE FROM university.administrator a USING university.employee e
                WHERE a.employee_id = e.employee_id AND e.account_id = {account.Id}
                """, ct);
    }

    private Task EnsureProfile(Account account, string firstName, CancellationToken ct)
    {
        if (account.Type == AccountType.Student)
            return Database.ExecuteSqlAsync($"""
                INSERT INTO university.student (account_id, student_number, first_name, last_name, middle_name, maiden_name,
                    birth_date, birth_place, is_male, citizenship_id)
                SELECT {account.Id}, {StudentLogin.Number(account.Login)}, {firstName}, last_name, middle_name, maiden_name,
                    birth_date, birth_place, is_male, citizenship_id
                FROM "Accounts" a LEFT JOIN university.employee e ON e.account_id = a."Id"
                WHERE a."Id" = {account.Id} ON CONFLICT (account_id) DO NOTHING
                """, ct);

        return Database.ExecuteSqlAsync($"""
            INSERT INTO university.employee (account_id, first_name, last_name, middle_name, maiden_name,
                birth_date, birth_place, is_male, citizenship_id)
            SELECT {account.Id}, {firstName}, last_name, middle_name, maiden_name,
                birth_date, birth_place, is_male, citizenship_id
            FROM "Accounts" a LEFT JOIN university.student s ON s.account_id = a."Id"
            WHERE a."Id" = {account.Id} ON CONFLICT (account_id) DO NOTHING
            """, ct);
    }
}
