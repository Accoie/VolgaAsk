using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Services;
using VolgaAsk.Domain.ValueObjects.Accounts;
using VolgaAsk.Infrastructure.Persistence.Accounts;

namespace VolgaAsk.Infrastructure.Persistence.Initialization;

public static class DatabaseInitializer
{
    public static async Task InitializeAsync(IServiceProvider services, IConfiguration configuration)
    {
        using IServiceScope scope = services.CreateScope();
        ApplicationDbContext db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
        await db.Database.EnsureCreatedAsync();
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync();
        await PostgresTransactionLock.AcquireTransactionLockAsync(db, Guid.Empty, CancellationToken.None);
        if (!await db.QueryActiveAdministratorIds().AnyAsync())
        {
            await CreateAdministratorAsync(db, scope.ServiceProvider, configuration);
        }

        await transaction.CommitAsync();
    }

    private static async Task CreateAdministratorAsync(ApplicationDbContext db, IServiceProvider services, IConfiguration configuration)
    {
        string GetRequiredSetting(string key)
        {
            return configuration[key] ?? throw new InvalidOperationException($"Задайте {key} в .env.");
        }

        AccountRegistration credentials = new AccountRegistration(GetRequiredSetting("ADMIN_LOGIN"), GetRequiredSetting("ADMIN_NAME"), GetRequiredSetting("ADMIN_PASSWORD"), Role.Admin);
        if (services.GetRequiredService<IAccountRegistrationValidator>().GetValidationError(credentials) != null)
        {
            throw new InvalidOperationException("Проверьте ADMIN_LOGIN, ADMIN_NAME и ADMIN_PASSWORD в .env.");
        }

        IPasswordService hasher = services.GetRequiredService<IPasswordService>();
        if (await db.Accounts.AnyAsync(account => account.Login == credentials.Login))
        {
            throw new InvalidOperationException("Нет активного администратора. Укажите свободный ADMIN_LOGIN для восстановления доступа.");
        }

        Account account = Account.Create(credentials.Login, credentials.Password, Role.Admin, hasher);
        db.Accounts.Add(account);
        AccountProfileWriter profiles = services.GetRequiredService<AccountProfileWriter>();
        ProfileRegistration profile = new(credentials.Name, Role.Admin);
        await profiles.CreateProfileAsync(account, profile, CancellationToken.None);
    }
}