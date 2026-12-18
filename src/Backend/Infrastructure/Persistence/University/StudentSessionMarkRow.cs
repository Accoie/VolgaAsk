namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class StudentSessionMarkRow
{
    public int StudentSessionMarkId { get; set; }

    public int StudentId { get; set; }

    public int WorkplanSubjectItemId { get; set; }

    public int DictMarkId { get; set; }
}