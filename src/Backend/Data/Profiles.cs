using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public record UserProfile(string FullName, string? StudentNumber,
    DateOnly? BirthDate, string? BirthPlace, string? Citizenship, string? Phone, string? Email,
    string? GroupName, short? Course, string? Faculty, string? Specialty, string? StudyForm,
    string? EducationLevel);

public sealed partial class AppDb
{
    private record DisplayName(Guid AccountId, string FirstName, string Initials);

    internal IQueryable<AccountInfo> AccountSummaries(Guid? id = null) =>
        from account in Accounts
        join profile in Database.SqlQuery<DisplayName>($"""
            SELECT account_id AS "AccountId", first_name AS "FirstName",
                concat(left(first_name, 1), left(last_name, 1)) AS "Initials"
            FROM university.active_profile
            """) on account.Id equals profile.AccountId
        where id == null || account.Id == id
        orderby account.Login
        select new AccountInfo(account.Id, account.Login, profile.FirstName,
            account.Type == AccountType.Student ? Role.Student :
                AdminIds.Contains(account.Id) ? Role.Admin : Role.Employee, account.IsActive, profile.Initials);

    internal Task<AccountInfo> AccountSummary(Guid id, CancellationToken ct) =>
        AccountSummaries(id).SingleAsync(ct);

    internal Task<UserProfile> Profile(Guid owner, CancellationToken ct) =>
        Database.SqlQuery<UserProfile>($"""
            SELECT d.full_name AS "FullName",
                d.student_number AS "StudentNumber", d.birth_date AS "BirthDate",
                d.birth_place AS "BirthPlace", d.citizenship AS "Citizenship",
                d.phone AS "Phone", d.email AS "Email", d."group" AS "GroupName",
                d.course AS "Course", d.faculty AS "Faculty", d.specialty AS "Specialty",
                d.study_form AS "StudyForm", d.education_level AS "EducationLevel"
            FROM university.document_profile d
            WHERE d.account_id = {owner}
            """).SingleAsync(ct);
}
