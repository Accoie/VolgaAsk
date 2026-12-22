using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Infrastructure.Persistence.University;

internal sealed class AccountRoleRow
{
    public AccountType RoleId { get; set; }

    public string RoleName { get; set; } = "";
}