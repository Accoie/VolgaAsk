using System.Security.Claims;

namespace VolgaAsk;

public static class Claims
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
            new(ClaimTypes.NameIdentifier, session.Info.Id.ToString()),
            new(ClaimTypes.Name, session.Info.Login),
            new("version", session.Version.ToString()),
            new(ClaimTypes.Role, session.Info.Role.ToString()),
        ];
        return new ClaimsPrincipal(new ClaimsIdentity(claims, "Cookies"));
    }
}