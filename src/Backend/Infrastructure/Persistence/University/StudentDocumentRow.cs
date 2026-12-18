namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class StudentDocumentRow
{
    public int StudentId { get; set; }

    [ProfileField]
    public string? PassportSeries { get; set; }

    [ProfileField]
    public string? PassportNumber { get; set; }

    [ProfileField]
    public string? PassportIssuedBy { get; set; }

    [ProfileField]
    public DateOnly? PassportIssueDate { get; set; }

    [ProfileField]
    public string? PassportDepartmentCode { get; set; }

    [ProfileField]
    public string? Inn { get; set; }

    [ProfileField]
    public string? Snils { get; set; }
}