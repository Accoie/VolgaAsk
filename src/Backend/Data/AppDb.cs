using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed partial class AppDb(DbContextOptions<AppDb> options) : DbContext(options)
{
    public DbSet<Account> Accounts => Set<Account>();
    public DbSet<Chat> Chats => Set<Chat>();
    public DbSet<Turn> Turns => Set<Turn>();
    public DbSet<ReviewOutboxMessage> ReviewOutbox => Set<ReviewOutboxMessage>();
    public DbSet<RecognizedDocument> RecognizedDocuments => Set<RecognizedDocument>();

    public async Task<bool> TryCreate(Account account, Role role, string name, CancellationToken ct)
    {
        await using var transaction = await Database.BeginTransactionAsync(ct);
        Accounts.Add(account);
        try
        {
            await SaveChangesAsync(ct);
            await SetProfile(account, role, name, ct);
            await transaction.CommitAsync(ct);
            return true;
        }
        catch (DbUpdateException e) when (e.InnerException is Npgsql.PostgresException { SqlState: "23505" })
        {
            return false;
        }
    }

    internal async Task ExecuteScript(string script)
    {
        var assembly = typeof(AppDb).Assembly;
        var resource = $"{assembly.GetName().Name}.Data.{script}.sql";
        using var reader = new StreamReader(assembly.GetManifestResourceStream(resource)!);
        await Database.ExecuteSqlRawAsync(await reader.ReadToEndAsync());
    }

    protected override void OnModelCreating(ModelBuilder model)
    {
        model.Entity<Account>().HasIndex(x => x.Login).IsUnique();
        model.Entity<ApplicationSource>().ToTable("ApplicationSources");
        model.Entity<RecognizedDocument>().HasOne(x => x.Source).WithOne()
            .HasForeignKey<ApplicationSource>(x => x.Id).OnDelete(DeleteBehavior.Cascade);
        model.Entity<RecognizedDocument>().HasOne<Account>().WithMany().HasForeignKey(x => x.CreatedBy)
            .OnDelete(DeleteBehavior.Restrict);
        model.Entity<Account>().Property(x => x.Type).HasColumnName("RoleId").HasConversion<short>();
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
