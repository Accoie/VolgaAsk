using Microsoft.AspNetCore.Identity;

namespace VolgaAsk.Infrastructure.Security;

public sealed class PasswordService(PasswordHasher<Account> hasher) : IPasswordService
{
    public string HashPassword(Account account, string password)
    {
        return hasher.HashPassword(account, password);
    }

    public bool Verify(Account account, string password)
    {
        PasswordVerificationResult result = hasher.VerifyHashedPassword(account, account.PasswordHash, password);
        if (result == PasswordVerificationResult.SuccessRehashNeeded)
        {
            account.Rehash(password, this);
        }

        return result != PasswordVerificationResult.Failed;
    }
}