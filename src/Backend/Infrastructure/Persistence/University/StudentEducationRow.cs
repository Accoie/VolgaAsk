namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class StudentEducationRow
{
    public const string ActiveStatus = "Обучается";

    public int StudentEducationId { get; set; }

    public int StudentId { get; set; }

    public int GroupId { get; set; }

    [ProfileField]
    public string? EducationForm { get; set; }

    [ProfileField]
    public string? EducationLevel { get; set; }

    [ProfileField]
    public string? FundingType { get; set; }

    [ProfileField]
    public DateOnly EnrollmentDate { get; set; }

    [ProfileField]
    public DateOnly? StudyStartDate { get; set; }

    [ProfileField]
    public DateOnly? GraduationDate { get; set; }

    [ProfileField]
    public string? RecordBookNumber { get; set; }

    [ProfileField]
    public string? ContractNumber { get; set; }

    [ProfileField]
    public DateOnly? ContractDate { get; set; }

    public string StudentStatus { get; set; } = "";

    [ProfileSource]
    public StudyGroupRow StudyGroup { get; set; } = null!;
}