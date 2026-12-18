using Microsoft.EntityFrameworkCore;

using VolgaAsk.Infrastructure.Persistence.University;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

/// <summary>Изменяет полномочия без удаления ранее заполненных профилей.</summary>
public sealed class AccountProfileWriter(ApplicationDbContext db)
{
    internal async Task CreateAsync(Account account, Role role, string name, CancellationToken cancellationToken)
    {
        if (role == Role.Student)
        {
            AddStudent(account, null, name);
        }
        else
        {
            await AddEmployeeAsync(account.Id, null, new EmployeeRegistration(name, role), cancellationToken);
        }

        await db.SaveChangesAsync(cancellationToken);
    }

    internal async Task AssignAsync(Account account, Role role, CancellationToken cancellationToken)
    {
        if (role == Role.Student)
        {
            await RestoreStudentAsync(account, cancellationToken);
            return;
        }

        int? employeeId = await db.Set<EmployeeRow>().Where(row => row.AccountId == account.Id)
            .Select(row => (int?)row.EmployeeId).SingleOrDefaultAsync(cancellationToken);
        if (employeeId.HasValue)
        {
            await SetAdministratorAsync(employeeId.Value, role == Role.Admin, cancellationToken);
            return;
        }

        StudentRow student = await db.Set<StudentRow>().AsNoTracking().SingleAsync(row => row.AccountId == account.Id, cancellationToken);
        await AddEmployeeAsync(account.Id, student, new EmployeeRegistration(student.FirstName, role), cancellationToken);
    }

    private async Task RestoreStudentAsync(Account account, CancellationToken cancellationToken)
    {
        EmployeeRow? employee = await db.Set<EmployeeRow>().AsNoTracking()
            .SingleOrDefaultAsync(row => row.AccountId == account.Id, cancellationToken);
        if (employee == null)
        {
            return;
        }

        await SetAdministratorAsync(employee.EmployeeId, false, cancellationToken);
        if (!await db.Set<StudentRow>().AnyAsync(row => row.AccountId == account.Id, cancellationToken))
        {
            AddStudent(account, employee, employee.FirstName ?? string.Empty);
        }
    }

    private void AddStudent(Account account, EmployeeRow? employee, string name)
    {
        db.Add(new StudentRow
        {
            AccountId = account.Id,
            StudentNumber = StudentLogin.GetStudentNumber(account.Login),
            FirstName = name.Trim(),
            LastName = employee?.LastName,
            MiddleName = employee?.MiddleName,
            MaidenName = employee?.MaidenName,
            BirthDate = employee?.BirthDate,
            BirthPlace = employee?.BirthPlace,
            IsMale = employee?.IsMale,
            CitizenshipId = employee?.CitizenshipId,
        });
    }

    private async Task AddEmployeeAsync(Guid id, StudentRow? student, EmployeeRegistration registration, CancellationToken cancellationToken)
    {
        EmployeeRow employee = new()
        {
            AccountId = id,
            FirstName = registration.Name.Trim(),
            LastName = student?.LastName,
            MiddleName = student?.MiddleName,
            MaidenName = student?.MaidenName,
            BirthDate = student?.BirthDate,
            BirthPlace = student?.BirthPlace,
            IsMale = student?.IsMale,
            CitizenshipId = student?.CitizenshipId,
        };
        db.Add(employee);
        if (registration.Role == Role.Admin)
        {
            await db.SaveChangesAsync(cancellationToken);
            GrantAdministrator(employee.EmployeeId);
        }
    }

    private void GrantAdministrator(int employeeId)
    {
        db.Add(new AdministratorRow { EmployeeId = employeeId, GrantedAt = DateTime.UtcNow });
    }

    private async Task SetAdministratorAsync(int employeeId, bool enabled, CancellationToken cancellationToken)
    {
        AdministratorRow? grant = await db.Set<AdministratorRow>().FindAsync([employeeId], cancellationToken);
        if (enabled && grant == null)
        {
            GrantAdministrator(employeeId);
        }
        else if (!enabled && grant != null)
        {
            db.Remove(grant);
        }
    }

    private sealed record EmployeeRegistration(string Name, Role Role);
}