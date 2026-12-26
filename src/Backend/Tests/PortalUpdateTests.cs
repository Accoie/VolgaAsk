using Microsoft.EntityFrameworkCore;

using Moq;

using VolgaAsk.Application.Contracts.Knowledge;
using VolgaAsk.Application.Ports.Knowledge;
using VolgaAsk.Application.Services.Knowledge;
using VolgaAsk.Application.UseCases.Knowledge;
using VolgaAsk.Infrastructure.Persistence.Knowledge;

using Xunit;

namespace VolgaAsk.Backend.Tests;

public sealed class PortalUpdateTests
{
    private readonly Guid _catalogDocumentId = Guid.NewGuid();
    private readonly Guid _originalId = Guid.NewGuid();

    [PostgresFact("TEST_KB_DATABASE")]
    public async Task Import_RequiresExplicitVersionAndKeepsOriginalDuringIndexing()
    {
        DbContextOptions<KnowledgeDbContext> options = new DbContextOptionsBuilder<KnowledgeDbContext>()
            .UseNpgsql(Environment.GetEnvironmentVariable("TEST_KB_DATABASE")).Options;
        await using KnowledgeDbContext db = new(options);
        await db.Database.EnsureCreatedAsync();
        await SeedCatalogAsync(db);
        KnowledgeReadRepository reader = new(db, new KnowledgeDocumentSearch(db));
        KnowledgeFilter filter = new() { Search = _catalogDocumentId.ToString(), Section = KnowledgeSection.All };
        KnowledgePage page = await reader.GetKnowledgePageAsync(filter, default);
        Assert.Equal("v2", Assert.Single(page.Items, item => !item.FromPortal).UpdateChecksum);
        Assert.True(Assert.Single(page.Items, item => item.FromPortal).CanImport);

        Mock<IPdfFileStorage> files = new();
        files.Setup(storage => storage.FindFilePath(It.IsAny<Guid>())).Returns("file.pdf");
        files.Setup(storage => storage.GetMetadataFileName("file.pdf")).Returns("file.pdf");
        KnowledgeRepository repository = new(db, files.Object);
        KnowledgeDocumentRegistrar registrar = new(repository, files.Object, Mock.Of<IOrphanedPdfCleanup>());
        Mock<IDocumentActualizerClient> client = new(MockBehavior.Strict);
        ImportPortalDocumentUseCase import = new(reader, client.Object, files.Object, registrar);
        ImportPortalDocumentRequest request = new(_catalogDocumentId, ReplacesId: _originalId, ExpectedChecksum: "v2");
        Assert.Null(await import.ExecuteAsync(new ImportPortalDocumentRequest(_catalogDocumentId), default));
        await Assert.ThrowsAsync<PortalVersionChangedException>(() => import.ExecuteAsync(request with { ExpectedChecksum = "stale" }, default));

        client.Setup(api => api.ImportAsync(_catalogDocumentId, It.IsAny<Guid>(), "v2", default)).ReturnsAsync("v2");
        Assert.NotNull(await import.ExecuteAsync(request, default));
        Assert.True(await reader.IsAvailableVersionAsync(_originalId, "v1", default));
        Assert.Equal(0, await repository.EnqueueDeletionAsync(_originalId, default));
        KnowledgePage pending = await reader.GetKnowledgePageAsync(filter, default);
        Assert.True(pending.HasPending);
        Assert.All(pending.Items, item => Assert.Null(item.UpdateChecksum));
    }

    private async Task SeedCatalogAsync(KnowledgeDbContext db)
    {
        string title = _catalogDocumentId.ToString();
        await db.Database.ExecuteSqlInterpolatedAsync($"""
            INSERT INTO kb_catalog_document (id, title, filename, url, checksum, available)
            VALUES ({_catalogDocumentId}, {title}, 'file.pdf', {title}, 'v2', true),
                   ({Guid.NewGuid()}, {title}, 'other.pdf', {title + "/other"}, NULL, true);
            INSERT INTO kb_document (id, title, filename, checksum, catalog_document_id, status, created_at, ocr_applied)
            VALUES ({_originalId}, {title}, 'file.pdf', 'v1', {_catalogDocumentId}, 'ready', now(), false);
            """);
    }
}