namespace VolgaAsk.Infrastructure.Persistence.Profiles;

internal class PersonProfileProjection<TPersonRow>
{
    [ProfileField]
    public required string FullName { get; init; }

    [ProfileField]
    public int? BirthYear { get; init; }

    [ProfileSource]
    public required TPersonRow Person { get; init; }
}