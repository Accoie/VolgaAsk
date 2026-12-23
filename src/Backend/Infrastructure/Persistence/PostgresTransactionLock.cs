using Microsoft.EntityFrameworkCore;

namespace VolgaAsk.Infrastructure.Persistence;

/// <summary>Блокировка PostgreSQL освобождается при завершении текущей транзакции.</summary>
internal static class PostgresTransactionLock
{
    internal static void Configure(ModelBuilder model)
    {
        model.Entity<SchemaName>().HasNoKey().ToView("pg_namespace", "pg_catalog").Property(row => row.Name).HasColumnName("nspname");
        model.HasDbFunction(() => TryAcquire(default)).HasName("pg_try_advisory_xact_lock").IsBuiltIn();
    }

    internal static async Task AcquireTransactionLockAsync(DbContext db, Guid resource, CancellationToken cancellationToken)
    {
        long key = BitConverter.ToInt64(resource.ToByteArray());
        if (db.Database.CurrentTransaction == null)
        {
            throw new InvalidOperationException("Для блокировки требуется транзакция.");
        }

        while (!await TryAcquireLockAsync(db, key, cancellationToken))
        {
            await Task.Delay(TimeSpan.FromMilliseconds(50), cancellationToken);
        }
    }

    private static Task<bool> TryAcquireLockAsync(DbContext db, long key, CancellationToken cancellationToken)
    {
        return db.Set<SchemaName>()
            .Where(schema => schema.Name == "pg_catalog")
            .Select(schema => TryAcquire(key))
            .SingleAsync(cancellationToken);
    }

    private static bool TryAcquire(long key)
    {
        throw new NotSupportedException("Функция блокировки выполняется только в PostgreSQL.");
    }

    private sealed class SchemaName
    {
        public string Name { get; set; } = "";
    }
}