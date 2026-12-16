using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Identity;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

public static class Auth
{
    public static void Configure(CookieAuthenticationOptions options)
    {
        options.Cookie.Name = "volgaask.session";
        options.Cookie.HttpOnly = true;
        options.Cookie.SameSite = SameSiteMode.Strict;
        options.ExpireTimeSpan = TimeSpan.FromHours(8);
        options.Events.OnRedirectToLogin = context => Status(context.Response, 401);
        options.Events.OnRedirectToAccessDenied = context => Status(context.Response, 403);
        options.Events.OnValidatePrincipal = ValidateSession;
    }

    private static Task Status(HttpResponse response, int status)
    {
        response.StatusCode = status;
        return Task.CompletedTask;
    }

    private static async Task ValidateSession(CookieValidatePrincipalContext context)
    {
        var db = context.HttpContext.RequestServices.GetRequiredService<AppDb>();
        var account = await db.Accounts.FindAsync(context.Principal!.AccountId());
        if (account is null || !account.Accepts(context.Principal!))
            context.RejectPrincipal();
        else
        {
            var role = await db.EffectiveRole(account, context.HttpContext.RequestAborted);
            if (!context.Principal!.IsInRole(role.ToString()))
                context.ReplacePrincipal(account.Principal(role));
        }
    }
}
