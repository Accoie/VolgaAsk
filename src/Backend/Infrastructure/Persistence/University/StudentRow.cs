namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class StudentRow
{
    public int StudentId { get; set; }

    public Guid AccountId { get; set; }

    [ProfileField]
    public string? StudentNumber { get; set; }

    public string? LastName { get; set; }

    public string FirstName { get; set; } = "";

    public string? MiddleName { get; set; }

    public string? MaidenName { get; set; }

    public bool? IsMale { get; set; }

    [ProfileField]
    public DateOnly? BirthDate { get; set; }

    [ProfileField]
    public string? BirthPlace { get; set; }

    public int? CitizenshipId { get; set; }

    [ProfileSource]
    public CitizenshipRow Citizenship { get; set; } = null!;

    [ProfileSource]
    public StudentContactRow StudentContact { get; set; } = null!;

    [ProfileSource]
    public StudentDocumentRow StudentDocument { get; set; } = null!;

    [ProfileSource]
    public StudentDormitoryRow StudentDormitory { get; set; } = null!;
}