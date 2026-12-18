using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Infrastructure.Persistence.Accounts;
using VolgaAsk.Infrastructure.Persistence.University;

namespace VolgaAsk.Infrastructure.Persistence.Initialization;

/// <summary>Явное заполнение локального стенда в режиме разработки.</summary>
public sealed class UniversityDemoSeeder(ApplicationDbContext db, IPasswordService passwords)
{
    private const string DemoPassword = "aaaaaa123";

    public async Task SeedAsync()
    {
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync();
        await PostgresTransactionLock.AcquireAsync(db, Guid.Empty, CancellationToken.None);
        Account student = await GetOrCreateAccountAsync("s000123250", Role.Student);
        Account employee = await GetOrCreateAccountAsync("demo.employee", Role.Employee);
        int citizenship = await GetOrCreateCitizenshipIdAsync();
        int id = await GetOrCreateStudentIdAsync(student, citizenship);
        await EnsureEmployeeAsync(employee.Id, citizenship);
        await AddDetailsAsync(id);
        await AddEducationAsync(id);
        await AddMarksAsync(id);
        await db.SaveChangesAsync();
        await transaction.CommitAsync();
    }

    private async Task<Account> GetOrCreateAccountAsync(string login, Role role)
    {
        Account? existing = await db.Accounts.SingleOrDefaultAsync(account => account.Login == login);
        if (existing == null)
        {
            return await InsertAsync(Account.Create(login, DemoPassword, role, passwords));
        }

        AccountInfo summary = await db.GetSummaryAsync(existing, CancellationToken.None);
        if (summary.Role != role || !existing.Authenticate(DemoPassword, passwords))
        {
            throw new InvalidOperationException($"Логин {login} уже занят другим аккаунтом.");
        }

        return existing;
    }

    private async Task<int> GetOrCreateCitizenshipIdAsync()
    {
        const string country = "Российская Федерация";
        CitizenshipRow row = await db.Set<CitizenshipRow>().SingleOrDefaultAsync(item => item.CitizenshipName == country)
            ?? await InsertAsync(new CitizenshipRow { CitizenshipName = country });
        return row.CitizenshipId;
    }

    private async Task<int> GetOrCreateStudentIdAsync(Account account, int citizenship)
    {
        StudentRow row = await db.Set<StudentRow>().SingleOrDefaultAsync(person => person.AccountId == account.Id)
            ?? await InsertAsync(new StudentRow
            {
                AccountId = account.Id,
                StudentNumber = StudentLogin.GetStudentNumber(account.Login),
                LastName = "Примерова",
                FirstName = "Анна",
                MiddleName = "Ивановна",
                BirthDate = new DateOnly(2005, 4, 15),
                BirthPlace = "Йошкар-Ола",
                IsMale = false,
                CitizenshipId = citizenship,
            });
        return row.StudentId;
    }

    private async Task EnsureEmployeeAsync(Guid id, int citizenship)
    {
        if (await db.Set<EmployeeRow>().AnyAsync(person => person.AccountId == id))
        {
            return;
        }

        db.Add(new EmployeeRow
        {
            AccountId = id,
            LastName = "Примеров",
            FirstName = "Павел",
            MiddleName = "Олегович",
            BirthDate = new DateOnly(1987, 2, 1),
            BirthPlace = "Казань",
            IsMale = true,
            CitizenshipId = citizenship,
        });
    }

    private async Task AddDetailsAsync(int id)
    {
        if (await db.FindAsync<StudentContactRow>(id) == null)
        {
            db.Add(new StudentContactRow
            {
                StudentId = id,
                PhoneNumber = "+7 (000) 000-00-01",
                Email = "student@example.invalid",
                RegistrationAddress = "г. Йошкар-Ола, ул. Тестовая, д. 1",
                ResidenceAddress = "г. Йошкар-Ола, ул. Учебная, д. 0",
            });
        }

        await AddDocumentsAsync(id);
    }

    private async Task AddDocumentsAsync(int id)
    {
        if (await db.FindAsync<StudentDocumentRow>(id) == null)
        {
            db.Add(new StudentDocumentRow
            {
                StudentId = id,
                PassportSeries = "0000",
                PassportNumber = "000000",
                PassportIssuedBy = "Тестовое подразделение",
                PassportIssueDate = new DateOnly(2025, 5, 1),
                PassportDepartmentCode = "000-000",
                Inn = "000000000001",
                Snils = "000-000-000 00",
            });
        }

        if (await db.FindAsync<StudentDormitoryRow>(id) == null)
        {
            db.Add(new StudentDormitoryRow
            {
                StudentId = id,
                DormitoryNumber = "3",
                RoomNumber = "302",
                Address = "г. Йошкар-Ола, ул. Учебная, д. 0",
                CheckInDate = new DateOnly(2023, 8, 31),
            });
        }
    }

    private async Task<int> GetOrCreateStudyGroupIdAsync()
    {
        const string faculty = "Факультет информатики и вычислительной техники";
        DepartmentRow department = await db.Set<DepartmentRow>().SingleOrDefaultAsync(row => row.DepartmentName == faculty)
            ?? await InsertAsync(new DepartmentRow { DepartmentName = faculty, ShortName = "ФИиВТ", DepartmentType = "Факультет" });
        SpecialtyRow specialty = await db.Set<SpecialtyRow>().SingleOrDefaultAsync(row => row.SpecialtyCode == "09.03.04")
            ?? await InsertAsync(new SpecialtyRow { SpecialtyCode = "09.03.04", SpecialtyName = "Программная инженерия", ShortName = "ПС" });
        StudyGroupRow study = await db.Set<StudyGroupRow>().SingleOrDefaultAsync(row => row.GroupName == "ПС-43")
            ?? await InsertAsync(new StudyGroupRow
            {
                GroupName = "ПС-43",
                Course = 4,
                GroupNumber = 3,
                DepartmentId = department.DepartmentId,
                SpecialtyId = specialty.SpecialtyId,
            });
        return study.GroupId;
    }

    private async Task AddEducationAsync(int id)
    {
        int groupId = await GetOrCreateStudyGroupIdAsync();
        DateOnly enrollment = new(2023, 9, 1);
        bool exists = await db.Set<StudentEducationRow>().AnyAsync(
            row => row.StudentId == id && row.GroupId == groupId && row.EnrollmentDate == enrollment);
        if (!exists)
        {
            db.Add(new StudentEducationRow
            {
                StudentId = id,
                GroupId = groupId,
                EducationForm = "очная",
                EducationLevel = "бакалавриат",
                FundingType = "Договор",
                EnrollmentDate = enrollment,
                GraduationDate = new DateOnly(2027, 6, 30),
                RecordBookNumber = "ПС-0001",
                ContractNumber = "ТЕСТ-001",
                ContractDate = new DateOnly(2023, 8, 15),
                StudentStatus = StudentEducationRow.ActiveStatus,
            });
        }
    }

    private async Task AddMarksAsync(int id)
    {
        if (await db.Set<StudentSessionMarkRow>().AnyAsync(row => row.StudentId == id))
        {
            return;
        }

        (int Id, string Subject, int Mark)[] results = [(1, "Основы программирования", 7), (2, "Математика", 1), (3, "Физика", 2)];
        foreach ((int subject, string title, int mark) in results)
        {
            if (await db.FindAsync<WorkplanSubjectItemRow>(subject) == null)
            {
                db.Add(new WorkplanSubjectItemRow { WorkplanSubjectItemId = subject, WorkplanSubjectItemName = title });
            }

            db.Add(new StudentSessionMarkRow { StudentId = id, WorkplanSubjectItemId = subject, DictMarkId = mark });
        }
    }

    private async Task<T> InsertAsync<T>(T row)
        where T : class
    {
        db.Add(row);
        await db.SaveChangesAsync();
        return row;
    }
}