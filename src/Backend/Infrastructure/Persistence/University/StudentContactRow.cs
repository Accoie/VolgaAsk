namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class StudentContactRow
{
    public int StudentId { get; set; }

    [ProfileField]
    public string? PhoneNumber { get; set; }

    [ProfileField]
    public string? Email { get; set; }

    [ProfileField]
    public string? RegistrationAddress { get; set; }

    [ProfileField]
    public string? ResidenceAddress { get; set; }
}