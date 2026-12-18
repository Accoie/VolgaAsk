namespace VolgaAsk.Infrastructure.Persistence;

internal static class SearchPattern
{
    internal const string Escape = "!";

    internal static string Contains(string search)
    {
        string term = search.Trim().Replace(Escape, Escape + Escape).Replace("%", Escape + "%").Replace("_", Escape + "_");
        return $"%{term}%";
    }
}