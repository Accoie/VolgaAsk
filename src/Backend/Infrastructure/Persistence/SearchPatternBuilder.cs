namespace VolgaAsk.Infrastructure.Persistence;

internal static class SearchPatternBuilder
{
    internal const string Escape = "!";

    internal static string BuildContainsPattern(string search)
    {
        string term = search.Trim().Replace(Escape, Escape + Escape).Replace("%", Escape + "%").Replace("_", Escape + "_");
        return $"%{term}%";
    }
}