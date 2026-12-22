using Microsoft.AspNetCore.Authentication.Cookies;

using VolgaAsk.Application.Contracts.Accounts;
using VolgaAsk.Application.UseCases.Accounts;
using VolgaAsk.Domain.Enums;

namespace VolgaAsk.Api.Authentication;

public static class SessionAuthentication
{
    public const string LoginPolicy = "login";
    public const string StaffRoles = nameof(Role.Admin) + "," + nameof(Role.Employee);

    public static void ConfigureSessionCookie(CookieAuthenticationOptions options)
    {
        options.Cookie.Name = "volgaask.session";
        options.Cookie.HttpOnly = true;
        options.Cookie.SameSite = SameSiteMode.Strict;
        options.ExpireTimeSpan = TimeSpan.FromHours(8);
        options.Events.OnRedirectToLogin = context => SetResponseStatusAsync(context.Response, 401);
        options.Events.OnRedirectToAccessDenied = context => SetResponseStatusAsync(context.Response, 403);
        options.Events.OnValidatePrincipal = ValidateSessionAsync;
    }

    private static Task SetResponseStatusAsync(HttpResponse response, int status)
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

        ValidateSessionUseCase validateSession = context.HttpContext.RequestServices.GetRequiredService<ValidateSessionUseCase>();
        if (!int.TryParse(principal.FindFirst("version")?.Value, out int version))
        {
            context.RejectPrincipal();
            return;
        }

        AccountSessionKey key = new(principal.GetAccountId(), version);
        AccountType type = principal.IsInRole(nameof(Role.Student)) ? AccountType.Student : AccountType.Employee;
        if (await validateSession.ExecuteAsync(key, type, context.HttpContext.RequestAborted) is not { } session)
        {
            context.RejectPrincipal();
            return;
        }

        if (!principal.IsInRole(session.Account.Role.ToString()))
        {
            context.ReplacePrincipal(session.CreatePrincipal());
            context.ShouldRenew = true;
        }
    }
}