using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.RateLimiting;

namespace VolgaAsk;

[ApiController]
[Route("api/auth")]
public sealed class AuthController(AccountSessions sessions) : ControllerBase
{
    [AllowAnonymous]
    [EnableRateLimiting("login")]
    [HttpPost("login")]
    public async Task<ActionResult<AccountInfo>> SignInAsync(Credentials input, CancellationToken cancellationToken)
    {
        if (await sessions.SignInAsync(input, cancellationToken) is not { } session)
        {
            return Unauthorized();
        }

        await HttpContext.SignInAsync(session.CreatePrincipal());
        return session.Info;
    }

    [HttpGet("me")]
    public AccountInfo GetCurrentAccount()
    {
        return sessions.GetCurrentAccount(User.GetAccountId());
    }

    [HttpGet("profile")]
    [ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
    public Task<UserProfile> GetProfileAsync(CancellationToken cancellationToken)
    {
        return sessions.GetProfileAsync(User.GetAccountId(), cancellationToken);
    }

    [HttpPost("logout")]
    public async Task<IActionResult> SignOutAsync()
    {
        await HttpContext.SignOutAsync();
        return NoContent();
    }
}