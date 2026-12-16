using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

internal static class DatabaseSetup
{
    internal static async Task Initialize(IServiceProvider services, IConfiguration config)
    {
        using var scope = services.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDb>();
        await db.Database.EnsureCreatedAsync();
        await using var transaction = await db.Database.BeginTransactionAsync();
        await db.Database.ExecuteSqlRawAsync("SELECT pg_advisory_xact_lock(hashtext('volgaask.bootstrap'))");
        var hasUniversitySchema = await db.Database
            .SqlQuery<bool>($"""SELECT to_regnamespace('university') IS NOT NULL AS "Value" """)
            .SingleAsync();
        if (!hasUniversitySchema)
            await db.ExecuteScript("University");
        if (!await db.Accounts.AnyAsync())
            await CreateAdmin(db, scope.ServiceProvider, config);
        await transaction.CommitAsync();
    }

    private static async Task CreateAdmin(AppDb db, IServiceProvider services, IConfiguration config)
    {
        string Required(string key) => config[key] ?? throw new InvalidOperationException($"Задайте {key} в .env.");
        var credentials = new Registration(Required("ADMIN_LOGIN"), Required("ADMIN_NAME"), Required("ADMIN_PASSWORD"), Role.Admin);
        if (!new CredentialRules().Validate(credentials).IsValid)
            throw new InvalidOperationException("Проверьте ADMIN_LOGIN, ADMIN_NAME и ADMIN_PASSWORD в .env.");
        var hasher = services.GetRequiredService<PasswordHasher<Account>>();
        var account = Account.Create(credentials.Login, credentials.Password, Role.Admin, hasher);
        db.Accounts.Add(account);
        await db.SaveChangesAsync();
        await db.SetProfile(account, Role.Admin, credentials.Name, CancellationToken.None);
    }
}
