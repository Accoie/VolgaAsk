using VolgaAsk.Application.Contracts;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class DocumentUploadRulesTests
{
    [Theory]
    [InlineData("file.PDF", DocumentUploadRules.MaxKnowledgePdfBytes, true)]
    [InlineData("file.pdf", DocumentUploadRules.MaxKnowledgePdfBytes + 1, false)]
    [InlineData("file.pdf", 0, false)]
    [InlineData("file.pdf.exe", 1, false)]
    public void IsValidKnowledgePdf_ChecksExtensionAndSize(string filename, long bytes, bool expected)
    {
        Assert.Equal(expected, DocumentUploadRules.IsValidKnowledgePdf(filename, bytes));
    }

    [Theory]
    [InlineData(" ")]
    [InlineData("file\n.pdf")]
    [InlineData("file\0.pdf")]
    public void IsValidFileName_RejectsBlankNamesAndControlCharacters(string filename)
    {
        Assert.False(DocumentUploadRules.IsValidFileName(filename));
    }

    [Fact]
    public void IsValidFileName_AcceptsOnlyNamesWithinTheLimit()
    {
        string filename = new('a', DocumentUploadRules.MaxFileNameLength);

        Assert.True(DocumentUploadRules.IsValidFileName(filename));
        Assert.False(DocumentUploadRules.IsValidFileName(filename + "a"));
    }
}