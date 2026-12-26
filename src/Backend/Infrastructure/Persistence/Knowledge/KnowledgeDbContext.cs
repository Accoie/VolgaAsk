using Microsoft.EntityFrameworkCore;

using VolgaAsk.Infrastructure.Persistence.Outbox;

namespace VolgaAsk.Infrastructure.Persistence.Knowledge;

public sealed class KnowledgeDbContext(DbContextOptions<KnowledgeDbContext> options) : DbContext(options)
{
    internal DbSet<KnowledgeDocument> Documents => Set<KnowledgeDocument>();

    internal DbSet<CatalogDocument> Catalog => Set<CatalogDocument>();

    internal DbSet<DocumentUpdate> Updates => Set<DocumentUpdate>();

    internal DbSet<DocumentLink> Links => Set<DocumentLink>();

    internal DbSet<IndexingOutboxMessage> Outbox => Set<IndexingOutboxMessage>();

    protected override void OnModelCreating(ModelBuilder model)
    {
        model.Entity<KnowledgeDocument>().ToTable("kb_document");
        model.Entity<CatalogDocument>().ToTable("kb_catalog_document");
        model.Entity<DocumentUpdate>().ToTable("kb_document_update").HasKey(update => update.DocumentId);
        model.Entity<DocumentUpdate>().HasOne<KnowledgeDocument>().WithMany().HasForeignKey(update => update.DocumentId);
        model.Entity<CatalogSync>().ToTable("kb_catalog_sync");
        model.Entity<DocumentLink>().ToTable("kb_document_relation").HasKey(link => new { link.DocumentId, link.TargetDocumentId });
        model.Entity<DocumentLink>().HasOne<KnowledgeDocument>().WithMany().HasForeignKey(link => link.DocumentId);
        model.Entity<IndexingOutboxMessage>().ToTable("kb_outbox_message").HasKey(message => message.MessageId);
        ColumnNamingConvention.ApplySnakeCaseColumnNames(model, null);
        PostgresTransactionLock.Configure(model);
    }
}