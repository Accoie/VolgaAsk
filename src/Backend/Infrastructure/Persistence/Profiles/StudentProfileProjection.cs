using VolgaAsk.Infrastructure.Persistence.University;

namespace VolgaAsk.Infrastructure.Persistence.Profiles;

internal sealed class StudentProfileProjection : PersonProfileProjection<StudentRow>
{
    [ProfileSource]
    public StudentEducationRow Education { get; init; } = null!;
}