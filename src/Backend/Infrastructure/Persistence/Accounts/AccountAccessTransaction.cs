using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

internal sealed class AccountAccessTransaction(
    ApplicationDbContext db,
    AccountProfileWriter profiles,
    IDbContextTransaction transaction) : IAccountAccessTransaction
{
    public async Task<AccountAccessChangeResult> CommitAccessChangeAsync(Guid administratorId, Account account, Role? role, CancellationToken cancellationToken)
    {
        if (!await db.QueryActiveAdministratorIds().ContainsAsync(administratorId, cancellationToken))
        {
            return AccountAccessChangeResult.Revoked;
        }

        if (role.HasValue)
        {
            await profiles.AssignProfileForRoleAsync(account, role.Value, cancellationToken);
        }

        await db.SaveChangesAsync(cancellationToken);
        if (!await db.QueryActiveAdministratorIds().AnyAsync(cancellationToken))
        {
            return AccountAccessChangeResult.LastAdministrator;
        }

        await transaction.CommitAsync(cancellationToken);
        return AccountAccessChangeResult.Applied;
    }

    public ValueTask DisposeAsync()
    {
        return transaction.DisposeAsync();
    }
}