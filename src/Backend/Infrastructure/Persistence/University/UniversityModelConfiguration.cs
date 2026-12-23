using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata.Builders;

using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Rules;

namespace VolgaAsk.Infrastructure.Persistence.University;

internal static class UniversityModelConfiguration
{
    internal static void Configure(ModelBuilder model)
    {
        ConfigureAccountRole(model);
        ConfigureCitizenship(model);
        ConfigureStudent(model);
        ConfigureEmployee(model);
        ConfigureAdministrator(model);
        ConfigureStudentContact(model);
        ConfigureStudentDocument(model);
        ConfigureStudentDormitory(model);
        ConfigureDepartment(model);
        ConfigureSpecialty(model);
        ConfigureStudyGroup(model);
        ConfigureStudentEducation(model);
        ConfigureWorkplanSubjectItem(model);
        ConfigureGrade(model);
        ConfigureStudentSessionMark(model);
        model.Entity<Account>().HasOne<AccountRoleRow>().WithMany().HasForeignKey(account => account.Type);
        ColumnNamingConvention.ApplySnakeCaseColumnNames(model, "university");
    }

    private static void ConfigureAccountRole(ModelBuilder model)
    {
        EntityTypeBuilder<AccountRoleRow> table = model.Entity<AccountRoleRow>();
        table.ToTable("account_role", "university");
        table.HasKey(row => row.RoleId);
        table.Property(row => row.RoleId).HasConversion<short>().ValueGeneratedNever();
        table.HasIndex(row => row.RoleName).IsUnique();
        table.HasData(Enum.GetValues<AccountType>().Select(type => new AccountRoleRow { RoleId = type, RoleName = type.ToString() }));
    }

    private static void ConfigureCitizenship(ModelBuilder model)
    {
        EntityTypeBuilder<CitizenshipRow> table = model.Entity<CitizenshipRow>();
        table.ToTable("citizenship", "university");
        table.HasKey(row => row.CitizenshipId);
        table.HasIndex(row => row.CitizenshipName).IsUnique();
    }

    private static void ConfigureStudent(ModelBuilder model)
    {
        EntityTypeBuilder<StudentRow> table = model.Entity<StudentRow>();
        table.ToTable("student", "university");
        table.HasKey(row => row.StudentId);
        table.HasIndex(row => row.AccountId).IsUnique();
        table.HasOne<Account>().WithMany().HasForeignKey(row => row.AccountId).OnDelete(DeleteBehavior.Cascade);
        table.HasIndex(row => row.StudentNumber).IsUnique();
        table.Property(row => row.StudentNumber).HasMaxLength(ProfileLimits.MaxStudentNumberLength);
        table.Property(row => row.LastName).HasMaxLength(ProfileLimits.MaxLastNameLength);
        table.Property(row => row.FirstName).HasMaxLength(ProfileLimits.MaxFirstNameLength);
        table.Property(row => row.MiddleName).HasMaxLength(ProfileLimits.MaxMiddleNameLength);
        table.Property(row => row.MaidenName).HasMaxLength(ProfileLimits.MaxLastNameLength);
        table.HasOne(row => row.Citizenship).WithMany().HasForeignKey(row => row.CitizenshipId).OnDelete(DeleteBehavior.Restrict);
    }

    private static void ConfigureEmployee(ModelBuilder model)
    {
        EntityTypeBuilder<EmployeeRow> table = model.Entity<EmployeeRow>();
        table.ToTable("employee", "university");
        table.HasKey(row => row.EmployeeId);
        table.HasIndex(row => row.AccountId).IsUnique();
        table.HasOne<Account>().WithMany().HasForeignKey(row => row.AccountId).OnDelete(DeleteBehavior.Cascade);
        table.HasIndex(row => row.EmployeeNumber).IsUnique();
        table.Property(row => row.EmployeeNumber).HasMaxLength(ProfileLimits.MaxEmployeeNumberLength);
        table.Property(row => row.LastName).HasMaxLength(ProfileLimits.MaxLastNameLength);
        table.Property(row => row.FirstName).HasMaxLength(ProfileLimits.MaxFirstNameLength);
        table.Property(row => row.MiddleName).HasMaxLength(ProfileLimits.MaxMiddleNameLength);
        table.Property(row => row.MaidenName).HasMaxLength(ProfileLimits.MaxLastNameLength);
        table.HasOne(row => row.Citizenship).WithMany().HasForeignKey(row => row.CitizenshipId).OnDelete(DeleteBehavior.Restrict);
    }

    private static void ConfigureAdministrator(ModelBuilder model)
    {
        EntityTypeBuilder<AdministratorRow> table = model.Entity<AdministratorRow>();
        table.ToTable("administrator", "university");
        table.HasKey(row => row.EmployeeId);
        table.Property(row => row.EmployeeId).ValueGeneratedNever();
        table.HasOne<EmployeeRow>().WithMany().HasForeignKey(row => row.EmployeeId).OnDelete(DeleteBehavior.Cascade);
    }

    private static void ConfigureStudentContact(ModelBuilder model)
    {
        EntityTypeBuilder<StudentContactRow> table = model.Entity<StudentContactRow>();
        table.ToTable("student_contact", "university");
        table.HasKey(row => row.StudentId);
        table.Property(row => row.StudentId).ValueGeneratedNever();
        table.HasOne<StudentRow>().WithOne(row => row.StudentContact)
            .HasForeignKey<StudentContactRow>(row => row.StudentId).OnDelete(DeleteBehavior.Cascade);
    }

    private static void ConfigureStudentDocument(ModelBuilder model)
    {
        EntityTypeBuilder<StudentDocumentRow> table = model.Entity<StudentDocumentRow>();
        table.ToTable("student_document", "university");
        table.HasKey(row => row.StudentId);
        table.Property(row => row.StudentId).ValueGeneratedNever();
        table.HasOne<StudentRow>().WithOne(row => row.StudentDocument)
            .HasForeignKey<StudentDocumentRow>(row => row.StudentId).OnDelete(DeleteBehavior.Cascade);
        table.Property(row => row.Inn).HasMaxLength(ProfileLimits.MaxInnLength);
    }

    private static void ConfigureStudentDormitory(ModelBuilder model)
    {
        EntityTypeBuilder<StudentDormitoryRow> table = model.Entity<StudentDormitoryRow>();
        table.ToTable("student_dormitory", "university");
        table.HasKey(row => row.StudentId);
        table.Property(row => row.StudentId).ValueGeneratedNever();
        table.HasOne<StudentRow>().WithOne(row => row.StudentDormitory)
            .HasForeignKey<StudentDormitoryRow>(row => row.StudentId).OnDelete(DeleteBehavior.Cascade);
    }

    private static void ConfigureDepartment(ModelBuilder model)
    {
        EntityTypeBuilder<DepartmentRow> table = model.Entity<DepartmentRow>();
        table.ToTable("department", "university");
        table.HasKey(row => row.DepartmentId);
        table.HasIndex(row => row.DepartmentName).IsUnique();
    }

    private static void ConfigureSpecialty(ModelBuilder model)
    {
        EntityTypeBuilder<SpecialtyRow> table = model.Entity<SpecialtyRow>();
        table.ToTable("specialty", "university");
        table.HasKey(row => row.SpecialtyId);
        table.HasIndex(row => row.SpecialtyCode).IsUnique();
    }

    private static void ConfigureStudyGroup(ModelBuilder model)
    {
        EntityTypeBuilder<StudyGroupRow> table = model.Entity<StudyGroupRow>();
        table.ToTable("study_group", "university");
        table.HasKey(row => row.GroupId);
        table.HasIndex(row => row.GroupName).IsUnique();
        table.Property(row => row.GroupName).HasMaxLength(ProfileLimits.MaxGroupNameLength);
        table.HasOne(row => row.Department).WithMany().HasForeignKey(row => row.DepartmentId).OnDelete(DeleteBehavior.Restrict);
        table.HasOne(row => row.Specialty).WithMany().HasForeignKey(row => row.SpecialtyId).OnDelete(DeleteBehavior.Restrict);
    }

    private static void ConfigureStudentEducation(ModelBuilder model)
    {
        EntityTypeBuilder<StudentEducationRow> table = model.Entity<StudentEducationRow>();
        table.ToTable("student_education", "university");
        table.HasKey(row => row.StudentEducationId);
        table.HasOne<StudentRow>().WithMany().HasForeignKey(row => row.StudentId).OnDelete(DeleteBehavior.Cascade);
        table.HasOne(row => row.StudyGroup).WithMany().HasForeignKey(row => row.GroupId).OnDelete(DeleteBehavior.Restrict);
        table.HasIndex(row => new { row.StudentId, row.GroupId, row.EnrollmentDate }).IsUnique();
    }

    private static void ConfigureWorkplanSubjectItem(ModelBuilder model)
    {
        EntityTypeBuilder<WorkplanSubjectItemRow> table = model.Entity<WorkplanSubjectItemRow>();
        table.ToTable("workplan_subject_item", "university");
        table.HasKey(row => row.WorkplanSubjectItemId);
        table.Property(row => row.WorkplanSubjectItemId).ValueGeneratedNever();
    }

    private static void ConfigureGrade(ModelBuilder model)
    {
        EntityTypeBuilder<GradeRow> table = model.Entity<GradeRow>();
        table.ToTable("dict_mark", "university");
        table.HasKey(row => row.DictMarkId);
        table.Property(row => row.DictMarkId).ValueGeneratedNever();
        table.HasData(
            new GradeRow { DictMarkId = 1, MarkDescription = "Неявка по неуважительной причине" },
            new GradeRow { DictMarkId = 2, MarkDescription = "Неявка по уважительной причине" },
            new GradeRow { DictMarkId = 3, MarkDescription = "Незачёт" },
            new GradeRow { DictMarkId = 4, MarkDescription = "Неудовлетворительно" },
            new GradeRow { DictMarkId = 5, MarkDescription = "Удовлетворительно" },
            new GradeRow { DictMarkId = 6, MarkDescription = "Хорошо" },
            new GradeRow { DictMarkId = 7, MarkDescription = "Отлично" },
            new GradeRow { DictMarkId = 8, MarkDescription = "Зачёт" });
    }

    private static void ConfigureStudentSessionMark(ModelBuilder model)
    {
        EntityTypeBuilder<StudentSessionMarkRow> table = model.Entity<StudentSessionMarkRow>();
        table.ToTable("student_session_mark", "university");
        table.HasKey(row => row.StudentSessionMarkId);
        table.HasOne<StudentRow>().WithMany().HasForeignKey(row => row.StudentId).OnDelete(DeleteBehavior.Cascade);
        table.HasOne<WorkplanSubjectItemRow>().WithMany().HasForeignKey(row => row.WorkplanSubjectItemId).OnDelete(DeleteBehavior.Restrict);
        table.HasOne<GradeRow>().WithMany().HasForeignKey(row => row.DictMarkId).OnDelete(DeleteBehavior.Restrict);
    }
}