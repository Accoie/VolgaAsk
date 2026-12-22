using System.Threading.RateLimiting;

using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.AspNetCore.Identity;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Services;
using VolgaAsk.Infrastructure.Security;

namespace VolgaAsk.Api.Bindings;

internal static class AccessBindings
{
    internal static void AddAccessControl(this IServiceCollection services, IConfiguration configuration)
    {
        services.AddSingleton<PasswordHasher<Account>>();
        services.AddSingleton<IPasswordService, PasswordService>();
        services.AddSingleton<IAccountRegistrationValidator, AccountRegistrationValidator>();
        services.AddAuthentication(CookieAuthenticationDefaults.AuthenticationScheme).AddCookie(SessionAuthentication.ConfigureSessionCookie);
        services.AddAuthorization(
            options => options.FallbackPolicy = new AuthorizationPolicyBuilder()
            .RequireAuthenticatedUser().Build());
        services.AddDataProtection().PersistKeysToFileSystem(new DirectoryInfo(configuration["KEYS_DIR"] ?? "/app/keys"));
        AddLoginLimit(services, configuration);
    }

    private static void AddLoginLimit(IServiceCollection services, IConfiguration configuration)
    {
        services.AddRateLimiter(options =>
        {
            options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
            if (configuration.GetValue<bool>("LoginLimitAtProxy"))
            {
                options.AddPolicy(SessionAuthentication.LoginPolicy, _ => RateLimitPartition.GetNoLimiter("proxy"));
                return;
            }

            options.AddPolicy(SessionAuthentication.LoginPolicy, CreateLoginPartition);
        });
    }

    private static RateLimitPartition<string> CreateLoginPartition(HttpContext context)
    {
        const int LoginAttemptsPerMinute = 60;
        string address = context.Connection.RemoteIpAddress?.ToString() ?? "local";
        return RateLimitPartition.GetFixedWindowLimiter(address, _ => new FixedWindowRateLimiterOptions
        {
            PermitLimit = LoginAttemptsPerMinute,
            Window = TimeSpan.FromMinutes(1),
        });
    }
}