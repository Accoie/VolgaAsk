using VolgaAsk.Application.Contracts.Recognition;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class RecognitionSearchCriteriaTests
{
    [Theory]
    [InlineData(0, 0, 0)]
    [InlineData(0, 10, null)]
    [InlineData(10, 0, null)]
    [InlineData(10, 3, 13)]
    public void InferTotal_OnlyUsesPartialPagesWithinRange(int offset, int rows, int? expected)
    {
        RecognitionSearchCriteria criteria = new(offset, Limit: 10);

        Assert.Equal(expected, criteria.InferTotal(rows));
    }
}