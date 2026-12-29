using System.Threading.RateLimiting;

using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.DataProtection;
using Microsoft.AspNetCore.DataProtection.KeyManagement;
using Microsoft.AspNetCore.DataProtection.Repositories;
using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.RateLimiting;
using Microsoft.Extensions.Options;

using VolgaAsk.Api.Authentication;
using VolgaAsk.Api.Options;
using VolgaAsk.Application.Ports.Accounts;
using VolgaAsk.Domain.Entities;
using VolgaAsk.Domain.Services;
using VolgaAsk.Infrastructure.Security;

namespace VolgaAsk.Api.Bindings;

internal static class AccessBindings
{
    internal static void AddAccessControl(this IServiceCollection services)
    {
        services.AddSingleton<PasswordHasher<Account>>();
        services.AddSingleton<IPasswordService, PasswordService>();
        services.AddSingleton<IAccountRegistrationValidator, AccountRegistrationValidator>();
        services.AddAuthentication(CookieAuthenticationDefaults.AuthenticationScheme).AddCookie(SessionAuthentication.ConfigureSessionCookie);
        services.AddAuthorization(
            options => options.FallbackPolicy = new AuthorizationPolicyBuilder()
            .RequireAuthenticatedUser().Build());
        services.AddDataProtection();
        services.AddOptions<KeyManagementOptions>()
            .Configure<IOptions<AccessOptions>, ILoggerFactory>(ConfigureKeyStorage);
        services.AddRateLimiter();
        services.AddOptions<RateLimiterOptions>()
            .Configure<IOptions<AccessOptions>>(ConfigureLoginLimit);
    }

    private static void ConfigureKeyStorage(
        KeyManagementOptions keys,
        IOptions<AccessOptions> access,
        ILoggerFactory loggerFactory)
    {
        DirectoryInfo directory = new(access.Value.KeysDirectory);
        keys.XmlRepository = new FileSystemXmlRepository(directory, loggerFactory);
    }

    private static void ConfigureLoginLimit(RateLimiterOptions options, IOptions<AccessOptions> access)
    {
        options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
        if (access.Value.LoginLimitAtProxy)
        {
            options.AddPolicy(SessionAuthentication.LoginPolicy, _ => RateLimitPartition.GetNoLimiter("proxy"));
            return;
        }

        options.AddPolicy(SessionAuthentication.LoginPolicy, CreateLoginPartition);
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