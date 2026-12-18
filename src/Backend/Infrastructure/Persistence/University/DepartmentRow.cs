namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class DepartmentRow
{
    public int DepartmentId { get; set; }

    [ProfileField]
    public string DepartmentName { get; set; } = "";

    public string? ShortName { get; set; }

    public string DepartmentType { get; set; } = "";
}