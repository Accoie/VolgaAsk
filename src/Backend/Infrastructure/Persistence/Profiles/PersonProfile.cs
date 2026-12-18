namespace VolgaAsk.Infrastructure.Persistence.Profiles;

internal class PersonProfile<T>
{
    [ProfileField]
    public required string FullName { get; init; }

    [ProfileSource]
    public required T Person { get; init; }
}