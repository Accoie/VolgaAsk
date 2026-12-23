using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Repositories;
using VolgaAsk.Domain.ValueObjects.Accounts;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

internal sealed class AccountAccessTransaction(
    ApplicationDbContext db,
    AccountProfileWriter profiles,
    IDbContextTransaction transaction) : IAccountAccessTransaction
{
    public async Task<AccountAccessChangeResult> CommitAccessChangeAsync(AccountAccessChange change, CancellationToken cancellationToken)
    {
        if (!await db.QueryActiveAdministratorIds().ContainsAsync(change.AdministratorId, cancellationToken))
        {
            return AccountAccessChangeResult.Revoked;
        }

        if (change.NewRole is Role role)
        {
            await profiles.AssignProfileForRoleAsync(change.Account, role, cancellationToken);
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