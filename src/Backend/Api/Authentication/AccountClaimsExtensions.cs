using System.Security.Claims;

using VolgaAsk.Application.Contracts.Accounts;

namespace VolgaAsk.Api.Authentication;

public static class AccountClaimsExtensions
{
    public static Guid GetAccountId(this ClaimsPrincipal user)
    {
        return Guid.TryParse(user.FindFirstValue(ClaimTypes.NameIdentifier), out Guid accountId)
                ? accountId
                : throw new InvalidOperationException("В сеансе отсутствует корректный идентификатор аккаунта.");
    }

    public static ClaimsPrincipal CreatePrincipal(this AccountSession session)
    {
        Claim[] claims =
        [
            new(ClaimTypes.NameIdentifier, session.Account.Id.ToString()),
            new(ClaimTypes.Name, session.Account.Login),
            new("version", session.Version.ToString()),
            new(ClaimTypes.Role, session.Account.Role.ToString()),
        ];
        return new ClaimsPrincipal(new ClaimsIdentity(claims, "Cookies"));
    }
}