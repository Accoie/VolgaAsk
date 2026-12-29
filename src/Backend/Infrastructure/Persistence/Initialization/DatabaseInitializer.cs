using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Services;
using VolgaAsk.Domain.ValueObjects.Accounts;
using VolgaAsk.Infrastructure.Options;
using VolgaAsk.Infrastructure.Persistence.Accounts;

namespace VolgaAsk.Infrastructure.Persistence.Initialization;

public sealed class DatabaseInitializer(IServiceScopeFactory scopes) : IHostedService
{
    public async Task StartAsync(CancellationToken cancellationToken)
    {
        using IServiceScope scope = scopes.CreateScope();
        ApplicationDbContext db = scope.ServiceProvider.GetRequiredService<ApplicationDbContext>();
        await db.Database.EnsureCreatedAsync(cancellationToken);
        await using IDbContextTransaction transaction = await db.Database.BeginTransactionAsync(cancellationToken);
        await PostgresTransactionLock.AcquireTransactionLockAsync(db, Guid.Empty, cancellationToken);
        if (!await db.QueryActiveAdministratorIds().AnyAsync(cancellationToken))
        {
            await CreateAdministratorAsync(db, scope.ServiceProvider, cancellationToken);
        }

        await transaction.CommitAsync(cancellationToken);
    }

    public Task StopAsync(CancellationToken cancellationToken)
    {
        return Task.CompletedTask;
    }

    private static async Task CreateAdministratorAsync(
        ApplicationDbContext db,
        IServiceProvider services,
        CancellationToken cancellationToken)
    {
        AdminOptions admin = services.GetRequiredService<IOptions<AdminOptions>>().Value;
        AccountRegistration credentials = new(admin.Login, admin.Name, admin.Password, Role.Admin);
        if (services.GetRequiredService<IAccountRegistrationValidator>().GetValidationError(credentials) != null)
        {
            throw new InvalidOperationException("Проверьте логин, имя и пароль администратора.");
        }

        IPasswordService hasher = services.GetRequiredService<IPasswordService>();
        if (await db.Accounts.AnyAsync(account => account.Login == credentials.Login, cancellationToken))
        {
            throw new InvalidOperationException("Нет активного администратора. Укажите свободный логин для восстановления доступа.");
        }

        Account account = Account.Create(credentials.Login, credentials.Password, Role.Admin, hasher);
        db.Accounts.Add(account);
        AccountProfileWriter profiles = services.GetRequiredService<AccountProfileWriter>();
        ProfileRegistration profile = new(credentials.Name, Role.Admin);
        await profiles.CreateProfileAsync(account, profile, cancellationToken);
    }
}