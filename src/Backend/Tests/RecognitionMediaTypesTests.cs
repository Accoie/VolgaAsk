using VolgaAsk.Application.Contracts.Recognition;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class RecognitionMediaTypesTests
{
    [Theory]
    [InlineData("text/plain; charset=utf-8", "text/plain")]
    [InlineData("IMAGE/JPEG", "image/jpeg")]
    [InlineData("application/pdf", "application/pdf")]
    [InlineData("application/zip", null)]
    [InlineData("text/plain, text/html", null)]
    [InlineData(null, null)]
    public void GetSupportedType_OnlyReturnsAllowedMediaTypes(string? input, string? expected)
    {
        Assert.Equal(expected, RecognitionMediaTypes.GetSupportedType(input));
    }
}