using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed class AppDb(DbContextOptions<AppDb> options) : DbContext(options)
{
    public DbSet<Account> Accounts => Set<Account>();
    public DbSet<Chat> Chats => Set<Chat>();
    public DbSet<Turn> Turns => Set<Turn>();
    public DbSet<RecognizedDocument> RecognizedDocuments => Set<RecognizedDocument>();

    public Task EnsureRecognizedDocuments() => Database.ExecuteSqlRawAsync("""
        CREATE TABLE IF NOT EXISTS "RecognizedDocuments" (
            "Id" uuid PRIMARY KEY,
            "TemplateId" text NOT NULL,
            "Revision" integer NOT NULL,
            "Values" jsonb NOT NULL,
            "SourcePath" text,
            "CreatedBy" uuid NOT NULL REFERENCES "Accounts" ("Id") ON DELETE RESTRICT,
            "CreatedAt" timestamptz NOT NULL
        );
        CREATE INDEX IF NOT EXISTS "IX_RecognizedDocuments_CreatedBy" ON "RecognizedDocuments" ("CreatedBy");
        """);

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

    public Task UpgradeAccounts() => Database.ExecuteSqlRawAsync("""
        DO $$
        BEGIN
            LOCK TABLE "Accounts" IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = current_schema() AND table_name = 'Accounts' AND column_name = 'StudentId'
            ) THEN
                ALTER TABLE "Accounts" RENAME COLUMN "StudentId" TO "Login";
                ALTER INDEX "IX_Accounts_StudentId" RENAME TO "IX_Accounts_Login";
                ALTER TABLE "Accounts" ADD COLUMN "Name" text;
                UPDATE "Accounts" SET "Name" = CASE
                    WHEN "Role" = 'Admin' THEN 'Администратор'
                    ELSE 'Пользователь'
                END;
                ALTER TABLE "Accounts" ALTER COLUMN "Name" SET NOT NULL;
            END IF;
        END;
        $$;
        ALTER TABLE "Chats" ADD COLUMN IF NOT EXISTS "Draft" text;
        ALTER TABLE "Turns" ADD COLUMN IF NOT EXISTS "FileId" uuid,
            ADD COLUMN IF NOT EXISTS "DocumentTitle" text, ADD COLUMN IF NOT EXISTS "Preview" text,
            ADD COLUMN IF NOT EXISTS "Report" text, ADD COLUMN IF NOT EXISTS "Revision" text,
            ADD COLUMN IF NOT EXISTS "AwaitingConfirmation" boolean NOT NULL DEFAULT false;
        """);

    protected override void OnModelCreating(ModelBuilder model)
    {
        model.Entity<Account>().HasIndex(x => x.Login).IsUnique();
        model.Entity<RecognizedDocument>().HasOne<Account>().WithMany().HasForeignKey(x => x.CreatedBy)
            .OnDelete(DeleteBehavior.Restrict);
        model.Entity<Account>().Property(x => x.Role).HasConversion<string>();
        model.Entity<Chat>().HasOne<Account>().WithMany().HasForeignKey(x => x.OwnerId);
        model.Entity<Chat>().HasMany(x => x.Turns).WithOne().HasForeignKey(x => x.ChatId);
        model.Entity<Chat>().HasIndex(x => new { x.OwnerId, x.UpdatedAt });
    }
}
