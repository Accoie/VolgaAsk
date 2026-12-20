namespace VolgaAsk.Infrastructure.Persistence.Profiles;

internal class PersonProfile<T>
{
    [ProfileField]
    public required string FullName { get; init; }

    [ProfileField]
    public int? BirthYear { get; init; }

    [ProfileSource]
    public required T Person { get; init; }
}