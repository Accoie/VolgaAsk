namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class StudentDormitoryRow
{
    public int StudentId { get; set; }

    [ProfileField]
    public string? DormitoryNumber { get; set; }

    [ProfileField]
    public string? RoomNumber { get; set; }

    [ProfileField]
    public string? Address { get; set; }

    [ProfileField]
    public DateOnly? CheckInDate { get; set; }
}