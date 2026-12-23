using Moq;

using VolgaAsk.Application.Contracts.Chat;
using VolgaAsk.Application.Ports.Chats;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Application.UseCases.Documents;
using VolgaAsk.Domain.ValueObjects.Chats;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class FindSourceFileUseCaseTests
{
    private readonly Mock<IChatAttachmentRepository> _attachments = new(MockBehavior.Strict);
    private readonly Mock<IKnowledgeReadRepository> _knowledge = new(MockBehavior.Strict);
    private readonly Mock<IPdfFileStorage> _storage = new(MockBehavior.Strict);
    private readonly AnswerSourceQuery _query = new(new ChatKey(Guid.NewGuid(), Guid.NewGuid()), 42, Guid.NewGuid());

    [Fact]
    public async Task ExecuteAsync_WhenDocumentIsNotInAnswer_DoesNotOpenFile()
    {
        SetSources(new AnswerSource(Guid.NewGuid().ToString(), 1, [1], "Document", "version"));
        FindSourceFileUseCase find = new(_attachments.Object, _knowledge.Object, _storage.Object);

        Assert.Null(await find.ExecuteAsync(_query, default));
    }

    [Theory]
    [InlineData(true, "source.pdf")]
    [InlineData(false, null)]
    public async Task ExecuteAsync_OnlyOpensTheCitedVersion(bool available, string? expected)
    {
        SetSources(new AnswerSource(_query.DocumentId.ToString(), 1, [1], "Document", "version"));
        _knowledge.Setup(repo => repo.IsAvailableVersionAsync(_query.DocumentId, "version", default)).ReturnsAsync(available);
        if (available)
        {
            _storage.Setup(storage => storage.FindFilePath(_query.DocumentId)).Returns("source.pdf");
        }

        FindSourceFileUseCase find = new(_attachments.Object, _knowledge.Object, _storage.Object);
        Assert.Equal(expected, await find.ExecuteAsync(_query, default));
    }

    private void SetSources(AnswerSource source)
    {
        _attachments.Setup(repo => repo.FindAnswerSourcesAsync(_query.Chat, _query.TurnId, default)).ReturnsAsync([source]);
    }
}