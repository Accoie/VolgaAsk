namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class CitizenshipRow
{
    public int CitizenshipId { get; set; }

    [ProfileField]
    public string CitizenshipName { get; set; } = "";
}