namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class StudyGroupRow
{
    private short _course;
    private short _groupNumber;

    public int GroupId { get; set; }

    [ProfileField]
    public string GroupName { get; set; } = "";

    [ProfileField]
    public short Course
    {
        get
        {
            return _course;
        }

        set
        {
            ArgumentOutOfRangeException.ThrowIfNegativeOrZero(value);
            _course = value;
        }
    }

    public short GroupNumber
    {
        get
        {
            return _groupNumber;
        }

        set
        {
            ArgumentOutOfRangeException.ThrowIfNegativeOrZero(value);
            _groupNumber = value;
        }
    }

    public int DepartmentId { get; set; }

    public int SpecialtyId { get; set; }

    [ProfileSource]
    public DepartmentRow Department { get; set; } = null!;

    [ProfileSource]
    public SpecialtyRow Specialty { get; set; } = null!;
}