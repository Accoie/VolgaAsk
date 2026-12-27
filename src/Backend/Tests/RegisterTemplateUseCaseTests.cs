using Moq;

using VolgaAsk.Application.Contracts;
using VolgaAsk.Application.Contracts.Templates;
using VolgaAsk.Application.Ports.Templates;
using VolgaAsk.Application.UseCases.Templates;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class RegisterTemplateUseCaseTests
{
    [Theory]
    [InlineData("file.docx.exe", 1)]
    [InlineData("file.docx", 0)]
    [InlineData("file.pdf", 1)]
    [InlineData("bad\nname.docx", 1)]
    [InlineData("file.docx", DocumentUploadRules.MaxTemplateBytes + 1)]
    public async Task ExecuteAsync_WhenFileIsInvalid_SkipsTemplateUpload(string filename, long length)
    {
        RegisterTemplateUseCase register = new(new Mock<ITemplateEditor>(MockBehavior.Strict).Object);
        TemplateUpload upload = new(filename, "Form", length, Stream.Null);

        TemplateResponse? response = await register.ExecuteAsync(upload, default);

        Assert.Null(response);
    }

    [Fact]
    public async Task ExecuteAsync_WhenTitleIsTooLong_SkipsTemplateUpload()
    {
        RegisterTemplateUseCase register = new(new Mock<ITemplateEditor>(MockBehavior.Strict).Object);
        string title = new('a', DocumentUploadRules.MaxTitleLength + 1);
        TemplateUpload upload = new("form.docx", title, 1, Stream.Null);

        Assert.Null(await register.ExecuteAsync(upload, default));
    }

    [Fact]
    public async Task ExecuteAsync_WhenFileIsValid_UploadsBaseNameAndTrimmedTitle()
    {
        using MemoryStream stream = new([1]);
        TemplateUpload upload = new(@"C:\folder\form.DOCX", " Form ", stream.Length, stream);
        TemplateResponse expected = new(200, "application/json", []);
        Mock<ITemplateEditor> editor = new(MockBehavior.Strict);
        TemplateUpload normalized = new("form.DOCX", "Form", stream.Length, stream);
        editor.Setup(client => client.UploadTemplateAsync(normalized, default)).ReturnsAsync(expected);
        RegisterTemplateUseCase register = new(editor.Object);

        TemplateResponse? response = await register.ExecuteAsync(upload, default);

        Assert.Same(expected, response);
    }
}