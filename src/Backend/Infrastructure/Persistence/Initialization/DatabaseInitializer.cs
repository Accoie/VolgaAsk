using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Infrastructure.Persistence.Accounts;

namespace VolgaAsk.Infrastructure.Persistence.Initialization;

public static class DatabaseInitializer
{
    public static async Task InitializeAsync(IServiceProvider services, IConfiguration config)
    {
        using IServiceScope scope = services.CreateScope();
        ApplicationDbContext db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
        await db.Database.EnsureCreatedAsync();
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync();
        await PostgresTransactionLock.AcquireAsync(db, Guid.Empty, CancellationToken.None);
        if (!await db.QueryActiveAdministratorIds().AnyAsync())
        {
            await CreateAdminAsync(db, scope.ServiceProvider, config);
        }

        await transaction.CommitAsync();
    }

    private static async Task CreateAdminAsync(ApplicationDbContext db, IServiceProvider services, IConfiguration config)
    {
        string Required(string key)
        {
            return config[key] ?? throw new InvalidOperationException($"Задайте {key} в .env.");
        }

        Registration credentials = new Registration(Required("ADMIN_LOGIN"), Required("ADMIN_NAME"), Required("ADMIN_PASSWORD"), Role.Admin);
        if (services.GetRequiredService<IRegistrationValidator>().GetValidationError(credentials) != null)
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
        await profiles.CreateAsync(account, Role.Admin, credentials.Name, CancellationToken.None);
    }
}