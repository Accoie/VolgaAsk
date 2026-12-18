namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class SpecialtyRow
{
    public int SpecialtyId { get; set; }

    [ProfileField]
    public string SpecialtyCode { get; set; } = "";

    [ProfileField]
    public string SpecialtyName { get; set; } = "";

    public string ShortName { get; set; } = "";
}