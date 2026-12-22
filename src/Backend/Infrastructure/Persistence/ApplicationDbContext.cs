using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata.Builders;

using VolgaAsk.Infrastructure.Persistence.Outbox;
using VolgaAsk.Infrastructure.Persistence.Recognition;
using VolgaAsk.Infrastructure.Persistence.University;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Persistence;

/// <summary>Конфигурация таблиц приложения.</summary>
public sealed class ApplicationDbContext(DbContextOptions<ApplicationDbContext> options, IConfiguration config) : DbContext(options)
{
    public DbSet<Account> Accounts => Set<Account>();

    public DbSet<Chat> Chats => Set<Chat>();

    public DbSet<Turn> Turns => Set<Turn>();

    public DbSet<ReviewOutboxMessage> ReviewOutbox => Set<ReviewOutboxMessage>();

    public DbSet<RecognizedDocument> RecognizedDocuments => Set<RecognizedDocument>();

    internal string ActiveStudentStatus { get; } = config["University:ActiveStatus"] ?? throw new InvalidOperationException("Set University:ActiveStatus.");

    protected override void OnModelCreating(ModelBuilder model)
    {
        PostgresTransactionLock.Configure(model);
        UniversityModelConfiguration.Configure(model);
        model.Entity<Account>().HasIndex(x => x.Login).IsUnique();
        model.Entity<Account>().Property(x => x.Type).HasColumnName("RoleId").HasConversion<short>();
        ConfigureChat(model);
        ConfigureRecognition(model);
        RecognitionRepository.Configure(model);
        ConfigureReviewQueue(model);
    }

    private static void ConfigureChat(ModelBuilder model)
    {
        model.Entity<Chat>().HasOne<Account>().WithMany().HasForeignKey(x => x.OwnerId);
        model.Entity<Chat>().HasMany(x => x.Turns).WithOne().HasForeignKey(x => x.ChatId);
        model.Entity<Chat>().HasIndex(x => new { x.OwnerId, x.UpdatedAt });
        model.Entity<Chat>().Property(x => x.ProcessingToken).IsConcurrencyToken();
        model.Entity<Chat>().Property(x => x.Draft).HasConversion(
            draft => draft == null ? null : ChatStateSerializer.SerializeDraft(draft),
            saved => saved == null ? null : ChatStateSerializer.DeserializeDraft(saved));
        model.Entity<Turn>().Property(x => x.Revision).HasConversion(
            revision => revision == null ? null : ChatStateSerializer.SerializeRevision(revision),
            saved => saved == null ? null : ChatStateSerializer.DeserializeRevision(saved));
        model.Entity<Turn>().Property(x => x.Sources).HasColumnType("jsonb").HasConversion(
            sources => sources == null ? null : ChatStateSerializer.SerializeSources(sources),
            saved => saved == null ? null : ChatStateSerializer.DeserializeSources(saved),
            new Microsoft.EntityFrameworkCore.ChangeTracking.ValueComparer<AnswerSource[]>(
                (left, right) => left == right,
                sources => sources.GetHashCode(),
                sources => sources));
    }

    private static void ConfigureRecognition(ModelBuilder model)
    {
        model.Entity<RecognizedDocument>().Property(x => x.Values).HasColumnType("jsonb");
        model.Entity<OriginalFile>().ToTable("ApplicationSources");
        model.Entity<RecognizedDocument>().HasOne(x => x.Source).WithOne()
            .HasForeignKey<OriginalFile>(x => x.Id).OnDelete(DeleteBehavior.Cascade);
        model.Entity<RecognizedDocument>().HasOne<Account>().WithMany().HasForeignKey(x => x.CreatedBy)
            .OnDelete(DeleteBehavior.Restrict);
    }

    private static void ConfigureReviewQueue(ModelBuilder model)
    {
        EntityTypeBuilder<ReviewOutboxMessage> outbox = model.Entity<ReviewOutboxMessage>().ToTable("document_review_outbox");
        outbox.HasKey(message => message.MessageId);
        outbox.HasOne(message => message.Turn).WithOne().HasForeignKey<ReviewOutboxMessage>(message => message.TurnId);
        outbox.Property(message => message.MessageId).HasColumnName("message_id").ValueGeneratedNever();
        outbox.Property(message => message.TurnId).HasColumnName("turn_id");
        outbox.Property(message => message.ChatId).HasColumnName("chat_id");
        outbox.Property(message => message.FileId).HasColumnName("file_id");
        outbox.Property(message => message.CreatedAt).HasColumnName("created_at");
        outbox.Property(message => message.PublishedAt).HasColumnName("published_at");
    }
}