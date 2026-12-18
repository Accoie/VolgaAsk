using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Storage;

namespace VolgaAsk.Infrastructure.Persistence.Accounts;

internal sealed class AccountAccessTransaction(
    ApplicationDbContext db,
    AccountProfileWriter profiles,
    IDbContextTransaction transaction) : IAccessTransaction
{
    public async Task<AccessChange> CommitAsync(Guid actor, Account account, Role? role, CancellationToken cancellationToken)
    {
        if (!await db.QueryActiveAdministratorIds().ContainsAsync(actor, cancellationToken))
        {
            return AccessChange.Revoked;
        }

        if (role.HasValue)
        {
            await profiles.AssignAsync(account, role.Value, cancellationToken);
        }

        await db.SaveChangesAsync(cancellationToken);
        if (!await db.QueryActiveAdministratorIds().AnyAsync(cancellationToken))
        {
            return AccessChange.LastAdministrator;
        }

        await transaction.CommitAsync(cancellationToken);
        return AccessChange.Applied;
    }

    public ValueTask DisposeAsync()
    {
        return transaction.DisposeAsync();
    }
}