namespace VolgaAsk.Application.Contracts.Accounts;

public sealed record UserProfile
{
    public required string FullName { get; init; }

    public string? StudentNumber { get; init; }

    public DateOnly? BirthDate { get; init; }

    public string? BirthPlace { get; init; }

    public string? Citizenship { get; init; }

    public string? Phone { get; init; }

    public string? Email { get; init; }

    public string? GroupName { get; init; }

    public short? Course { get; init; }

    public string? Faculty { get; init; }

    public string? Specialty { get; init; }

    public string? StudyForm { get; init; }

    public string? EducationLevel { get; init; }
}