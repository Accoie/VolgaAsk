using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

internal static class UniversitySeed
{
    private const string DemoPassword = "aaaaaa123";

    /// <summary>Создаёт учебные профили только при явном запуске с --seed-university.</summary>
    internal static async Task Run(IServiceProvider services)
    {
        using var scope = services.CreateScope();
        var provider = scope.ServiceProvider;
        var db = provider.GetRequiredService<AppDb>();
        var hasher = provider.GetRequiredService<PasswordHasher<Account>>();
        await using var transaction = await db.Database.BeginTransactionAsync();
        await AddDemo(db, hasher, "s000123250", Role.Student);
        await AddDemo(db, hasher, "demo.employee", Role.Employee);
        await db.SaveChangesAsync();
        await db.ExecuteScript("DemoProfiles");
        await transaction.CommitAsync();
    }

    private static async Task AddDemo(AppDb db, PasswordHasher<Account> hasher, string login,
        Role role)
    {
        var existing = await db.Accounts.SingleOrDefaultAsync(a => a.Login == login);
        if (existing is null)
        {
            db.Accounts.Add(Account.Create(login, DemoPassword, role, hasher));
            return;
        }

        if (await db.EffectiveRole(existing, CancellationToken.None) != role || !existing.Authenticate(DemoPassword, hasher))
            throw new InvalidOperationException($"Логин {login} уже занят другим аккаунтом.");
    }
}
