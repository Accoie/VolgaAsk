using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed record KbDocument(Guid Id, string Title, string Filename, DateOnly? Date, string Status,
    string? ErrorCode, bool OcrApplied, DateOnly? EffectiveDate, Guid[] TargetIds);
public sealed record PortalDocument(Guid Id, string Url, string Title, string Filename, string? Checksum, bool InLibrary,
    bool OtherCopy);
public sealed record PortalSync(DateTime? Refreshed, string? Error);

public sealed class KbStore(DbContextOptions<KbStore> options) : DbContext(options)
{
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

    public Task<int> Import(Guid id, PortalImport input, CancellationToken ct) =>
        Database.ExecuteSqlInterpolatedAsync($"""
            INSERT INTO kb_documents(id,title,filename,checksum,source,status,document_date,effective_date,catalog_id)
            SELECT {id},title,filename,checksum,url,'queued',{input.Date},{input.EffectiveDate},kb_catalog.id FROM kb_catalog
            WHERE kb_catalog.id={input.CatalogId} AND available AND checksum={input.Checksum} ON CONFLICT DO NOTHING
            """, ct);

    public Task<int> Upload(Guid id, string title, string filename, DateOnly date, DateOnly? effectiveDate, string hash, byte[] pdf, CancellationToken ct) =>
        Database.ExecuteSqlInterpolatedAsync($"""
            INSERT INTO kb_documents(id,title,filename,document_date,effective_date,checksum,status,payload)
            VALUES ({id},{title},{filename},{date},{effectiveDate},{hash},'queued',{pdf}) ON CONFLICT DO NOTHING
            """, ct);

    public async Task<bool> Enqueue(Guid id, Guid[]? targets, Func<Task<int>> insert, CancellationToken ct)
    {
        await using var transaction = await Database.BeginTransactionAsync(ct);
        if (await insert() != 1) return false;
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
        await transaction.CommitAsync(ct);
        return true;
    }

    public async Task<int> Delete(Guid id, CancellationToken ct)
    {
        var removed = await Database.ExecuteSqlInterpolatedAsync($"DELETE FROM kb_documents WHERE id={id} AND status='failed' AND error_code IS DISTINCT FROM 'index_cleared'", ct);
        if (removed == 1) return removed;
        return await Database.ExecuteSqlInterpolatedAsync($"""
        UPDATE kb_documents SET status='deleting',
            checksum=CASE WHEN status='failed' THEN id::text ELSE checksum END
        WHERE id={id} AND (status='ready' OR (status='failed' AND error_code='index_cleared'))
        """, ct);
    }
}
