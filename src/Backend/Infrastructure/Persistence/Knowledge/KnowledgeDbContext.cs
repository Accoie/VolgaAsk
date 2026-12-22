using Microsoft.EntityFrameworkCore;

using VolgaAsk.Infrastructure.Persistence.Outbox;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeDbContext(DbContextOptions<KnowledgeDbContext> options) : DbContext(options)
{
    internal DbSet<KnowledgeDocument> Documents => Set<KnowledgeDocument>();

    internal DbSet<CatalogEntry> Catalog => Set<CatalogEntry>();

    internal DbSet<DocumentLink> Links => Set<DocumentLink>();

    internal DbSet<IndexingOutboxMessage> Outbox => Set<IndexingOutboxMessage>();

    protected override void OnModelCreating(ModelBuilder model)
    {
        model.Entity<KnowledgeDocument>().ToTable("kb_documents");
        model.Entity<CatalogEntry>().ToTable("kb_catalog");
        model.Entity<CatalogSync>().ToTable("kb_sync");
        model.Entity<DocumentLink>().ToTable("kb_document_relations").HasKey(link => new { link.DocumentId, link.TargetDocumentId });
        model.Entity<DocumentLink>().HasOne<KnowledgeDocument>().WithMany().HasForeignKey(link => link.DocumentId);
        model.Entity<IndexingOutboxMessage>().ToTable("kb_outbox").HasKey(message => message.MessageId);
        ColumnNamingConvention.ApplySnakeCaseColumnNames(model, null);
        PostgresTransactionLock.Configure(model);
    }
}