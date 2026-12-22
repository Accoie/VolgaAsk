using Microsoft.EntityFrameworkCore;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.ValueObjects;
using VolgaAsk.Infrastructure.Persistence.University;

namespace VolgaAsk.Infrastructure.Persistence.Profiles;

/// <summary>Проекция разрешённых для автозаполнения полей университета.</summary>
internal static class AccountProfileQueries
{
    internal static async Task<UserProfile> GetAccountProfileAsync(this ApplicationDbContext db, AccountSummary owner, CancellationToken cancellationToken)
    {
        return Account.GetAccountType(owner.Role) switch
        {
            AccountType.Student => await db.GetStudentProfileAsync(owner.Id, cancellationToken),
            AccountType.Employee => await db.GetEmployeeProfileAsync(owner.Id, cancellationToken),
            _ => throw new InvalidOperationException("Неизвестный тип аккаунта."),
        };
    }

    internal static async Task<Dictionary<string, FieldValue>> GetAutofillValuesAsync(
        this ApplicationDbContext db,
        AccountSummary owner,
        string[] keys,
        CancellationToken cancellationToken)
    {
        if (keys.Length == 0)
        {
            return [];
        }

        if (Account.GetAccountType(owner.Role) == AccountType.Employee)
        {
            return await ProfileFieldProjection.ReadSelectedFieldsAsync(db.QueryEmployeeDetails(owner.Id), keys, cancellationToken);
        }

        bool shouldIncludeEducation = ProfileFieldProjection.RequiresSource<StudentEducationRow>(keys);
        return await ProfileFieldProjection.ReadSelectedFieldsAsync(db.QueryStudentDetails(owner.Id, shouldIncludeEducation), keys, cancellationToken);
    }

    private static Task<UserProfile> GetEmployeeProfileAsync(this ApplicationDbContext db, Guid accountId, CancellationToken cancellationToken)
    {
        return db.QueryEmployeeDetails(accountId)
            .Select(row => new UserProfile
            {
                FullName = row.FullName,
                BirthDate = row.Person.BirthDate,
                BirthPlace = row.Person.BirthPlace,
                Citizenship = row.Person.Citizenship.CitizenshipName,
            }).SingleAsync(cancellationToken);
    }

    private static Task<UserProfile> GetStudentProfileAsync(this ApplicationDbContext db, Guid accountId, CancellationToken cancellationToken)
    {
        return db.QueryStudentDetails(accountId)
            .Select(row => new UserProfile
            {
                FullName = row.FullName,
                StudentNumber = row.Person.StudentNumber,
                BirthDate = row.Person.BirthDate,
                BirthPlace = row.Person.BirthPlace,
                Citizenship = row.Person.Citizenship.CitizenshipName,
                Phone = row.Person.StudentContact.PhoneNumber,
                Email = row.Person.StudentContact.Email,
                GroupName = row.Education.StudyGroup.GroupName,
                Course = row.Education.StudyGroup.Course,
                Faculty = row.Education.StudyGroup.Department.DepartmentName,
                Specialty = row.Education.StudyGroup.Specialty.SpecialtyName,
                StudyForm = row.Education.EducationForm,
                EducationLevel = row.Education.EducationLevel,
            }).SingleAsync(cancellationToken);
    }
}