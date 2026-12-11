using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public sealed class ReviewWorker(IServiceScopeFactory scopes, ILogger<ReviewWorker> logger) : BackgroundService
{
    private const string ReviewIncomplete = "Проверка не завершена. Документ доступен для скачивания.";

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                if (await ProcessNext(stoppingToken)) continue;
            }
            catch (Exception ex) when (!stoppingToken.IsCancellationRequested)
            {
                logger.LogError(ex, "Ошибка очереди проверки документов");
            }
            await Task.Delay(TimeSpan.FromSeconds(2), stoppingToken);
        }
    }

    private async Task<bool> ProcessNext(CancellationToken ct)
    {
        using var scope = scopes.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDb>();
        await using var transaction = await db.Database.BeginTransactionAsync(ct);
        var pending = await db.Turns.FromSqlRaw("""
            SELECT * FROM "Turns" WHERE "FileId" IS NOT NULL AND "Report" = ''
            ORDER BY "Id" LIMIT 1 FOR UPDATE SKIP LOCKED
            """).ToListAsync(ct);
        if (pending.Count == 0) return false;
        var turn = pending[0];
        var documents = scope.ServiceProvider.GetRequiredService<Documents>();
        try
        {
            turn.SetReport(await documents.Review(turn.ChatId, turn.FileId!.Value, true, ct));
        }
        catch (ReviewException ex)
        {
            turn.SetReport(ex.Message);
        }
        catch (Exception ex) when (!ct.IsCancellationRequested)
        {
            logger.LogWarning(ex, "Не завершена проверка документа {FileId}", turn.FileId);
            turn.SetReport(ReviewIncomplete);
        }
        await db.SaveChangesAsync(ct);
        await transaction.CommitAsync(ct);
        return true;
    }
}
