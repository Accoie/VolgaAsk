using Microsoft.AspNetCore.Identity;

using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Services;

namespace VolgaAsk.Infrastructure.Security;

public sealed class PasswordService(PasswordHasher<Account> hasher) : IPasswordService
{
    public string HashPassword(Account account, string password)
    {
        return hasher.HashPassword(account, password);
    }

    public bool VerifyPassword(Account account, string password)
    {
        PasswordVerificationResult result = hasher.VerifyHashedPassword(account, account.PasswordHash, password);
        if (result == PasswordVerificationResult.SuccessRehashNeeded)
        {
            account.UpdatePasswordHash(password, this);
        }

        return result != PasswordVerificationResult.Failed;
    }
}