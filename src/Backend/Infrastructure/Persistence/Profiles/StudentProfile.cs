using VolgaAsk.Infrastructure.Persistence.University;

namespace VolgaAsk.Infrastructure.Persistence.Profiles;

internal sealed class StudentProfile : PersonProfile<StudentRow>
{
    [ProfileSource]
    public StudentEducationRow Education { get; init; } = null!;
}