using Microsoft.AspNetCore.Authentication.Cookies;

namespace VolgaAsk;

public static class Auth
{
    public const string StaffRoles = nameof(Role.Admin) + "," + nameof(Role.Employee);

    public static void Configure(CookieAuthenticationOptions options)
    {
        options.Cookie.Name = "volgaask.session";
        options.Cookie.HttpOnly = true;
        options.Cookie.SameSite = SameSiteMode.Strict;
        options.ExpireTimeSpan = TimeSpan.FromHours(8);
        options.Events.OnRedirectToLogin = context => SetStatusAsync(context.Response, 401);
        options.Events.OnRedirectToAccessDenied = context => SetStatusAsync(context.Response, 403);
        options.Events.OnValidatePrincipal = ValidateSessionAsync;
    }

    private static Task SetStatusAsync(HttpResponse response, int status)
    {
        response.StatusCode = status;
        return Task.CompletedTask;
    }

    private static async Task ValidateSessionAsync(CookieValidatePrincipalContext context)
    {
        if (context.Principal is not { } principal)
        {
            context.RejectPrincipal();
            return;
        }

        AccountSessions sessions = context.HttpContext.RequestServices.GetRequiredService<AccountSessions>();
        if (!int.TryParse(principal.FindFirst("version")?.Value, out int version))
        {
            context.RejectPrincipal();
            return;
        }

        SessionKey key = new(principal.GetAccountId(), version);
        AccountType type = principal.IsInRole(nameof(Role.Student)) ? AccountType.Student : AccountType.Employee;
        if (await sessions.ValidateAsync(key, type, context.HttpContext.RequestAborted) is not { } session)
        {
            context.RejectPrincipal();
            return;
        }

        if (!principal.IsInRole(session.Info.Role.ToString()))
        {
            context.ReplacePrincipal(session.CreatePrincipal());
            context.ShouldRenew = true;
        }
    }
}