using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed class AppDb(DbContextOptions<AppDb> options) : DbContext(options)
{
    public DbSet<Account> Accounts => Set<Account>();
    public DbSet<Chat> Chats => Set<Chat>();
    public DbSet<Turn> Turns => Set<Turn>();
    public DbSet<ReviewOutboxMessage> ReviewOutbox => Set<ReviewOutboxMessage>();
    public DbSet<RecognizedDocument> RecognizedDocuments => Set<RecognizedDocument>();

    public async Task<bool> TryCreate(Account account, CancellationToken ct)
    {
        Accounts.Add(account);
        try
        {
            await SaveChangesAsync(ct);
            return true;
        }
        catch (DbUpdateException e) when (e.InnerException is Npgsql.PostgresException { SqlState: "23505" })
        {
            return false;
        }
    }

    internal Task MigrateApplicationSources() => Database.ExecuteSqlRawAsync("""
        CREATE TABLE IF NOT EXISTS "ApplicationSources" (
            "Id" uuid PRIMARY KEY REFERENCES "RecognizedDocuments" ("Id") ON DELETE CASCADE,
            "Filename" text NOT NULL,
            "ContentType" text NOT NULL,
            "Content" bytea NOT NULL,
            "Transcript" text NOT NULL
        );
        """);

    internal Task MigrateReviewOutbox() => Database.ExecuteSqlRawAsync("""
        DO $$
        BEGIN
            IF to_regclass('document_review_outbox') IS NOT NULL THEN RETURN; END IF;
            LOCK TABLE "Turns" IN SHARE UPDATE EXCLUSIVE MODE;
            IF to_regclass('document_review_outbox') IS NOT NULL THEN RETURN; END IF;

            CREATE TABLE document_review_outbox (
                message_id uuid PRIMARY KEY,
                turn_id bigint NOT NULL REFERENCES "Turns" ("Id") ON DELETE CASCADE,
                chat_id uuid NOT NULL,
                file_id uuid NOT NULL,
                created_at timestamptz NOT NULL DEFAULT now(),
                published_at timestamptz
            );
            CREATE UNIQUE INDEX "IX_document_review_outbox_turn_id" ON document_review_outbox (turn_id);
            INSERT INTO document_review_outbox (message_id, turn_id, chat_id, file_id)
            SELECT gen_random_uuid(), "Id", "ChatId", "FileId" FROM "Turns"
            WHERE "FileId" IS NOT NULL AND "Report" = '';
        END $$;
        """);

    protected override void OnModelCreating(ModelBuilder model)
    {
        model.Entity<Account>().HasIndex(x => x.Login).IsUnique();
        model.Entity<ApplicationSource>().ToTable("ApplicationSources");
        model.Entity<RecognizedDocument>().HasOne(x => x.Source).WithOne()
            .HasForeignKey<ApplicationSource>(x => x.Id).OnDelete(DeleteBehavior.Cascade);
        model.Entity<RecognizedDocument>().HasOne<Account>().WithMany().HasForeignKey(x => x.CreatedBy)
            .OnDelete(DeleteBehavior.Restrict);
        model.Entity<Account>().Property(x => x.Role).HasConversion<string>();
        model.Entity<Chat>().HasOne<Account>().WithMany().HasForeignKey(x => x.OwnerId);
        model.Entity<Chat>().HasMany(x => x.Turns).WithOne().HasForeignKey(x => x.ChatId);
        model.Entity<Chat>().HasIndex(x => new { x.OwnerId, x.UpdatedAt });
        var outbox = model.Entity<ReviewOutboxMessage>().ToTable("document_review_outbox");
        outbox.HasKey(message => message.MessageId);
        outbox.HasOne(message => message.Turn).WithOne().HasForeignKey<ReviewOutboxMessage>(message => message.TurnId);
        outbox.Property(message => message.MessageId).HasColumnName("message_id").ValueGeneratedNever();
        outbox.Property(message => message.TurnId).HasColumnName("turn_id");
        outbox.Property(message => message.ChatId).HasColumnName("chat_id");
        outbox.Property(message => message.FileId).HasColumnName("file_id");
        outbox.Property(message => message.CreatedAt).HasColumnName("created_at").HasDefaultValueSql("now()");
        outbox.Property(message => message.PublishedAt).HasColumnName("published_at");
    }
}
