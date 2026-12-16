using System.Security.Claims;
using Microsoft.AspNetCore.Identity;

namespace VolgaAsk;

public enum AccountType : short { Student = 1, Employee = 2 }
public enum Role : short { Student = 1, Employee = 2, Admin = 3 }

public sealed class Account
{
    public Guid Id { get; private set; } = Guid.NewGuid();
    public string Login { get; private set; } = "";
    public string PasswordHash { get; private set; } = "";
    public bool IsActive { get; private set; } = true;
    public int SessionVersion { get; private set; }
    public AccountType Type { get; private set; }

    public static Account Create(string login, string password, Role role, PasswordHasher<Account> hasher)
    {
        var account = new Account { Login = login, Type = TypeFor(role) };
        account.PasswordHash = hasher.HashPassword(account, password);
        return account;
    }

    public bool Authenticate(string password, PasswordHasher<Account> hasher)
    {
        var result = hasher.VerifyHashedPassword(this, PasswordHash, password);
        if (result == PasswordVerificationResult.SuccessRehashNeeded)
            PasswordHash = hasher.HashPassword(this, password);
        return result != PasswordVerificationResult.Failed;
    }

    public bool ChangeRole(Guid actor, Role role)
    {
        if (Id == actor && role != Role.Admin)
            return false;
        Type = TypeFor(role);
        return true;
    }

    internal static AccountType TypeFor(Role role) => role switch
    {
        Role.Student => AccountType.Student,
        Role.Employee or Role.Admin => AccountType.Employee,
        _ => throw new ArgumentOutOfRangeException(nameof(role))
    };

    public void SetActive(bool active)
    {
        if (IsActive == active) return;
        IsActive = active;
        SessionVersion++;
    }

    public bool Accepts(ClaimsPrincipal principal) =>
        IsActive && principal.FindFirst("version")?.Value == SessionVersion.ToString();

    public ClaimsPrincipal Principal(Role effectiveRole) => new(new ClaimsIdentity(new[]
    {
        new Claim(ClaimTypes.NameIdentifier, Id.ToString()),
        new Claim(ClaimTypes.Name, Login),
        new Claim("version", SessionVersion.ToString()),
        new Claim(ClaimTypes.Role, effectiveRole.ToString())
    }, "Cookies"));
}
