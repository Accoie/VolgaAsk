using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Identity;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.RateLimiting;
using Microsoft.EntityFrameworkCore;

namespace VolgaAsk;

[ApiController, Route("api/auth")]
public sealed class AuthController(AppDb db, PasswordHasher<Account> hasher) : ControllerBase
{
    [AllowAnonymous, EnableRateLimiting("login"), HttpPost("login")]
    public async Task<ActionResult<AccountInfo>> Login(Credentials input, CancellationToken ct)
    {
        var account = await db.Accounts.SingleOrDefaultAsync(x => x.Login == input.Login, ct);
        if (input.Password.Length > 128 || account is null || !account.IsActive || !account.Authenticate(input.Password, hasher))
            return Unauthorized();
        await db.SaveChangesAsync(ct);
        var summary = await db.AccountSummary(account.Id, ct);
        await HttpContext.SignInAsync(account.Principal(summary.Role));
        return summary;
    }

    [HttpGet("me")]
    public Task<AccountInfo> Me(CancellationToken ct) => db.AccountSummary(User.AccountId(), ct);

    [HttpGet("profile"), ResponseCache(NoStore = true, Location = ResponseCacheLocation.None)]
    public Task<UserProfile> Profile(CancellationToken ct) => db.Profile(User.AccountId(), ct);

    [HttpPost("logout")]
    public async Task<IActionResult> Logout()
    {
        await HttpContext.SignOutAsync();
        return NoContent();
    }
}
