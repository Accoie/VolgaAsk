namespace VolgaAsk.Application.Contracts.Recognition;

public sealed record RecognitionSearchCriteria(int Offset = 0, int Limit = PaginationOptions.HistoryLimit, string? Search = null, int UtcOffsetMinutes = 0)
{
    public int? InferTotal(int rowCount)
    {
        if (rowCount >= Limit)
        {
            return null;
        }

        if (Offset > 0 && rowCount == 0)
        {
            return null;
        }

        return Offset + rowCount;
    }
}