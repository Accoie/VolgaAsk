using VolgaAsk.Infrastructure.Persistence.University;

namespace VolgaAsk.Infrastructure.Persistence.Profiles;

internal static class ProfileProjectionQueries
{
    internal static IQueryable<PersonProfileProjection<EmployeeRow>> QueryEmployeeDetails(this ApplicationDbContext db, Guid accountId)
    {
        return from employee in db.Set<EmployeeRow>()
               where employee.AccountId == accountId
               select new PersonProfileProjection<EmployeeRow>
               {
                   Person = employee,
                   BirthYear = GetBirthYear(employee.BirthDate),
                   FullName = FormatFullName(employee.LastName, employee.FirstName, employee.MiddleName),
               };
    }

    internal static IQueryable<StudentProfileProjection> QueryStudentDetails(this ApplicationDbContext db, Guid accountId, bool shouldIncludeEducation = true)
    {
        IQueryable<StudentRow> students = db.Set<StudentRow>().Where(student => student.AccountId == accountId);
        if (!shouldIncludeEducation)
        {
            return students.Select(student => new StudentProfileProjection
            {
                Person = student,
                BirthYear = GetBirthYear(student.BirthDate),
                FullName = FormatFullName(student.LastName, student.FirstName, student.MiddleName),
            });
        }

        return from student in students
               join enrollment in db.QueryUnambiguousActiveEnrollments() on student.StudentId equals enrollment.StudentId into matches
               from education in matches.DefaultIfEmpty()
               select new StudentProfileProjection
               {
                   Person = student,
                   BirthYear = GetBirthYear(student.BirthDate),
                   Education = education,
                   FullName = FormatFullName(student.LastName, student.FirstName, student.MiddleName),
               };
    }

    private static IQueryable<StudentEducationRow> QueryUnambiguousActiveEnrollments(this ApplicationDbContext db)
    {
        IQueryable<StudentEducationRow> isActive = db.Set<StudentEducationRow>().Where(row => row.StudentStatus == db.ActiveStudentStatus);
        return isActive.Where(row => !isActive.Any(other => other.StudentId == row.StudentId && other.StudentEducationId != row.StudentEducationId));
    }

    private static int? GetBirthYear(DateOnly? birthDate)
    {
        return birthDate?.Year;
    }

    private static string FormatFullName(string? last, string? first, string? middle)
    {
        return string.Join(" ", new[] { last, first, middle }.Where(part => !string.IsNullOrWhiteSpace(part)));
    }
}