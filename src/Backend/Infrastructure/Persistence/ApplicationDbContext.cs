using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata.Builders;

using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.ValueObjects.Chats;
using VolgaAsk.Infrastructure.Persistence.Outbox;
using VolgaAsk.Infrastructure.Persistence.Recognition;
using VolgaAsk.Infrastructure.Persistence.University;
using VolgaAsk.Infrastructure.Serialization;

namespace VolgaAsk.Infrastructure.Persistence;

/// <summary>Конфигурация таблиц приложения.</summary>
public sealed class ApplicationDbContext(DbContextOptions<ApplicationDbContext> options, IConfiguration configuration) : DbContext(options)
{
    public DbSet<Account> Accounts => Set<Account>();

    public DbSet<Chat> Chats => Set<Chat>();

    public DbSet<Turn> Turns => Set<Turn>();

    public DbSet<ReviewOutboxMessage> ReviewOutbox => Set<ReviewOutboxMessage>();

    public DbSet<RecognizedDocument> RecognizedDocuments => Set<RecognizedDocument>();

    internal string ActiveStudentStatus { get; } = configuration["University:ActiveStatus"] ?? throw new InvalidOperationException("Set University:ActiveStatus.");

    protected override void OnModelCreating(ModelBuilder model)
    {
        PostgresTransactionLock.Configure(model);
        UniversityModelConfiguration.Configure(model);
        model.Entity<Account>().HasIndex(account => account.Login).IsUnique();
        model.Entity<Account>().Property(account => account.Type).HasColumnName("RoleId").HasConversion<short>();
        ConfigureChat(model);
        ConfigureRecognition(model);
        RecognitionReadRepository.ConfigureSearchFunctions(model);
        ConfigureReviewQueue(model);
    }

    private static void ConfigureChat(ModelBuilder model)
    {
        model.Entity<Chat>().HasOne<Account>().WithMany().HasForeignKey(chat => chat.OwnerId);
        model.Entity<Chat>().HasMany(chat => chat.Turns).WithOne().HasForeignKey(turn => turn.ChatId);
        model.Entity<Chat>().HasIndex(chat => new { chat.OwnerId, chat.UpdatedAt });
        model.Entity<Chat>().Property(chat => chat.ProcessingToken).IsConcurrencyToken();
        model.Entity<Chat>().Property(chat => chat.Draft).HasConversion(
            draft => draft == null ? null : ChatStateSerializer.SerializeDraft(draft),
            saved => saved == null ? null : ChatStateSerializer.DeserializeDraft(saved));
        model.Entity<Turn>().Property(turn => turn.Revision).HasConversion(
            revision => revision == null ? null : ChatStateSerializer.SerializeRevision(revision),
            saved => saved == null ? null : ChatStateSerializer.DeserializeRevision(saved));
        model.Entity<Turn>().Property(turn => turn.Sources).HasColumnType("jsonb").HasConversion(
            sources => sources == null ? null : ChatStateSerializer.SerializeSources(sources),
            saved => saved == null ? null : ChatStateSerializer.DeserializeSources(saved),
            new Microsoft.EntityFrameworkCore.ChangeTracking.ValueComparer<AnswerSource[]>(
                (left, right) => left == right,
                sources => sources.GetHashCode(),
                sources => sources));
    }

    private static void ConfigureRecognition(ModelBuilder model)
    {
        model.Entity<RecognizedDocument>().Property(document => document.Values).HasColumnType("jsonb");
        model.Entity<OriginalFile>().ToTable("ApplicationSources");
        model.Entity<RecognizedDocument>().HasOne(document => document.Source).WithOne()
            .HasForeignKey<OriginalFile>(file => file.Id).OnDelete(DeleteBehavior.Cascade);
        model.Entity<RecognizedDocument>().HasOne<Account>().WithMany().HasForeignKey(document => document.CreatedBy)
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