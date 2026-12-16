using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed record KbDocument(Guid Id, string Title, string Filename, DateOnly? Date, string Status,
    string? ErrorCode, bool OcrApplied, DateOnly? EffectiveDate, Guid[] TargetIds);
public sealed record PortalDocument(Guid Id, string Url, string Title, string Filename, string? Checksum, bool InLibrary,
    bool OtherCopy);
public sealed record PortalSync(DateTime? Refreshed, string? Error);

public sealed class KbStore(DbContextOptions<KbStore> options, KbFiles files) : DbContext(options)
{
    public DbSet<OutboxMessage> Outbox => Set<OutboxMessage>();

    protected override void OnModelCreating(ModelBuilder model)
    {
        var outbox = model.Entity<OutboxMessage>().ToTable("kb_outbox");
        outbox.HasKey(message => message.MessageId);
        outbox.Property(message => message.MessageId).HasColumnName("message_id").ValueGeneratedNever();
        outbox.Property(message => message.MessageType).HasColumnName("message_type");
        outbox.Property(message => message.DocumentId).HasColumnName("document_id");
        outbox.Property(message => message.CreatedAt).HasColumnName("created_at").HasDefaultValueSql("now()");
        outbox.Property(message => message.PublishedAt).HasColumnName("published_at");
    }

    public Task<bool> IsAvailableVersion(Guid id, string? version, CancellationToken ct) =>
        Database.SqlQuery<Guid>($"""
            SELECT id AS "Value" FROM kb_documents
            WHERE id={id} AND status='ready' AND checksum={version}
            """).AnyAsync(ct);

    public Task<List<KbDocument>> Documents(CancellationToken ct) => Database.SqlQuery<KbDocument>($"""
        SELECT id AS "Id", title AS "Title", filename AS "Filename", document_date AS "Date",
               status AS "Status", error_code AS "ErrorCode", ocr_applied AS "OcrApplied",
               effective_date AS "EffectiveDate", ARRAY(SELECT target_document_id
                   FROM kb_document_relations WHERE document_id=d.id) AS "TargetIds"
        FROM kb_documents d ORDER BY created_at DESC
        """).ToListAsync(ct);

    public Task<List<PortalDocument>> Catalog(CancellationToken ct) => Database.SqlQuery<PortalDocument>($"""
        WITH entries AS (
            SELECT c.id AS "Id", c.url AS "Url", c.title AS "Title", c.filename AS "Filename", c.checksum AS "Checksum",
                EXISTS(SELECT 1 FROM kb_documents d WHERE d.checksum=c.checksum AND d.status<>'failed') AS "InLibrary",
                EXISTS(SELECT 1 FROM kb_documents d WHERE d.status='ready' AND d.checksum<>c.checksum
                    AND d.catalog_id=c.id) AS "OtherCopy"
            FROM kb_catalog c WHERE c.available
        )
        SELECT * FROM (
            SELECT DISTINCT ON (coalesce("Checksum","Id"::text)) * FROM entries
            ORDER BY coalesce("Checksum","Id"::text), "OtherCopy" DESC, "Id"
        ) catalog ORDER BY "Title", "Id"
        """).ToListAsync(ct);

    public Task<PortalSync?> Sync(CancellationToken ct) => Database.SqlQuery<PortalSync>($"""
        SELECT refreshed AS "Refreshed", error AS "Error" FROM kb_sync
        """).FirstOrDefaultAsync(ct);

    public Task<PortalDocument?> FindAvailableCatalogDocument(Guid catalogId, CancellationToken ct) =>
        Database.SqlQuery<PortalDocument>($"""
            SELECT id AS "Id", url AS "Url", title AS "Title", filename AS "Filename", checksum AS "Checksum",
                   false AS "InLibrary", false AS "OtherCopy"
            FROM kb_catalog WHERE id={catalogId} AND available
            """).SingleOrDefaultAsync(ct);

    public async Task<bool> Register(Guid id, string title, string filename, string checksum, DateOnly? date,
        DateOnly? effectiveDate, Guid[]? targets, PortalDocument? catalog, CancellationToken ct)
    {
        await using var transaction = await Database.BeginTransactionAsync(ct);
        await LockDocumentFiles(id, ct);
        if (!File.Exists(files.Original(id))) throw new FileNotFoundException("Сохранённый PDF недоступен для регистрации.");
        var catalogId = catalog?.Id;
        var source = catalog?.Url;
        var inserted = await Database.ExecuteSqlInterpolatedAsync($"""
            INSERT INTO kb_documents(id,title,filename,checksum,source,status,document_date,effective_date,catalog_id)
            SELECT {id},{title},{filename},{checksum},{source},'queued',{date},{effectiveDate},{catalogId}
            WHERE NOT {catalogId.HasValue} OR EXISTS (
                SELECT 1 FROM kb_catalog WHERE id={catalogId} AND available AND url={source}
            )
            ON CONFLICT DO NOTHING
            """, ct);
        if (inserted != 1) return false;
        var ids = targets?.Distinct().ToArray() ?? [];
        if (ids.Length > 0)
        {
            var linked = await Database.ExecuteSqlInterpolatedAsync($"""
                INSERT INTO kb_document_relations(document_id,target_document_id)
                SELECT {id},id FROM kb_documents WHERE id=ANY({ids}) AND status='ready'
                ORDER BY id FOR SHARE
                """, ct);
            if (linked != ids.Length) return false;
        }
        Outbox.Add(new OutboxMessage { MessageType = OutboxMessage.IndexDocument, DocumentId = id });
        await SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        return true;
    }

    public async Task<int> Delete(Guid id, CancellationToken ct)
    {
        await using var transaction = await Database.BeginTransactionAsync(ct);
        var changed = await Database.ExecuteSqlInterpolatedAsync($"""
        UPDATE kb_documents SET status='deleting',
            checksum=CASE WHEN status='failed' THEN id::text ELSE checksum END
        WHERE id={id} AND status IN ('queued', 'indexing', 'ready', 'failed')
        """, ct);
        if (changed != 1) return changed;
        Outbox.Add(new OutboxMessage { MessageType = OutboxMessage.DeleteDocument, DocumentId = id });
        await SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        return changed;
    }

    private Task LockDocumentFiles(Guid id, CancellationToken ct) =>
        Database.ExecuteSqlInterpolatedAsync($"SELECT pg_advisory_xact_lock(hashtextextended({id.ToString("D")}, 0))", ct);

    public Task<bool> DocumentExists(Guid id, CancellationToken ct) =>
        Database.SqlQuery<bool>($"SELECT EXISTS(SELECT 1 FROM kb_documents WHERE id={id}) AS \"Value\"").SingleAsync(ct);

    public async Task RemoveUnregisteredFile(Guid id, CancellationToken ct)
    {
        await using var transaction = await Database.BeginTransactionAsync(ct);
        await LockDocumentFiles(id, ct);
        if (!await DocumentExists(id, ct)) File.Delete(files.Original(id));
        await transaction.CommitAsync(ct);
    }
}
