using VolgaAsk.Domain.Enums;
using VolgaAsk.Domain.Services;

namespace VolgaAsk.Domain.Entities;

public sealed class Account
{
    public const int MaxPasswordLengthCharacters = 128;

    public Guid Id { get; private set; } = Guid.NewGuid();

    public string Login { get; private set; } = "";

    public string PasswordHash { get; private set; } = "";

    public bool IsActive { get; private set; } = true;

    public int SessionVersion { get; private set; }

    public AccountType Type { get; private set; }

    public static Account Create(string login, string password, Role role, IPasswordService hasher)
    {
        Account account = new Account { Login = login, Type = GetAccountType(role) };
        account.PasswordHash = hasher.HashPassword(account, password);
        return account;
    }

    public bool Authenticate(string password, IPasswordService hasher)
    {
        if (!IsActive || password.Length > MaxPasswordLengthCharacters)
        {
            return false;
        }

        return hasher.VerifyPassword(this, password);
    }

    public void UpdatePasswordHash(string password, IPasswordService hasher)
    {
        PasswordHash = hasher.HashPassword(this, password);
    }

    public bool ChangeRole(Guid administratorId, Role role)
    {
        if (Id == administratorId && role != Role.Admin)
        {
            return false;
        }

        Type = GetAccountType(role);
        return true;
    }

    public void SetActive(bool isActive)
    {
        if (IsActive == isActive)
        {
            return;
        }

        IsActive = isActive;
        SessionVersion++;
    }

    public static AccountType GetAccountType(Role role)
    {
        return role switch
        {
            Role.Student => AccountType.Student,
            Role.Employee or Role.Admin => AccountType.Employee,
            _ => throw new ArgumentOutOfRangeException(nameof(role)),
        };
    }
}