namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class EmployeeRow
{
    public int EmployeeId { get; set; }

    public Guid AccountId { get; set; }

    public string? EmployeeNumber { get; set; }

    public string? LastName { get; set; }

    public string? FirstName { get; set; }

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
}